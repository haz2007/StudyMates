"""Downloading a calendar by link: only public addresses, limited size, redirects checked."""

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Iterable
from typing import Any

import httpcore
import pytest

from app.integrations import ics_fetch
from app.integrations.ics_fetch import (
    MAX_ICS_BYTES,
    IcsFetchError,
    fetch_ics,
    is_public_address,
    normalize_url,
)

CALENDAR = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
PUBLIC_IP = "93.184.216.34"


def http_response(
    status: int = 200, body: bytes = CALENDAR, headers: dict[str, str] | None = None
) -> list[bytes]:
    lines = [f"HTTP/1.1 {status} X", "Connection: close", f"Content-Length: {len(body)}"]
    lines += [f"{name}: {value}" for name, value in (headers or {}).items()]
    return [("\r\n".join(lines) + "\r\n\r\n").encode(), body]


class FakeNetwork(httpcore.AsyncNetworkBackend):
    """Serves one prepared response per connection and remembers where it connected."""

    def __init__(self, *responses: list[bytes]) -> None:
        self.responses = list(responses)
        self.connected: list[tuple[str, int]] = []
        self.requests: list[bytes] = []
        self.bad_certificate = False

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 - httpcore's interface
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        self.connected.append((host, port))
        self.requests.append(b"")
        network = self

        class Stream(httpcore.AsyncMockStream):
            async def write(self, buffer: bytes, timeout: float | None = None) -> None:  # noqa: ASYNC109
                network.requests[-1] += buffer

            async def start_tls(self, *args: Any, **kwargs: Any) -> httpcore.AsyncNetworkStream:
                if network.bad_certificate:
                    raise ssl.SSLCertVerificationError("unable to get local issuer certificate")
                return self

        return Stream(list(self.responses.pop(0)))

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


def resolver(table: dict[str, list[str]]) -> ics_fetch.Resolver:
    async def resolve(host: str, port: int) -> list[str]:
        try:
            return [str(ipaddress.ip_address(host))]  # a literal resolves to itself
        except ValueError:
            return table.get(host, [PUBLIC_IP])

    return resolve


class TestUrls:
    @pytest.mark.parametrize(
        ("raw", "normalized"),
        [
            ("webcal://example.com/cal.ics", "https://example.com/cal.ics"),
            ("  https://example.com/a?b=1  ", "https://example.com/a?b=1"),
            ("http://example.com", "http://example.com/"),
            ("https://example.com/cal.ics#part", "https://example.com/cal.ics"),
        ],
    )
    def test_normalized(self, raw: str, normalized: str) -> None:
        assert normalize_url(raw) == normalized

    @pytest.mark.parametrize(
        "raw",
        [
            "file:///etc/passwd",
            "ftp://example.com/cal.ics",
            "gopher://example.com",
            "https://",
            "example.com/cal.ics",
            "https://user:secret@example.com/cal.ics",
            "https://example.com:99999/",
        ],
    )
    def test_rejected(self, raw: str) -> None:
        with pytest.raises(IcsFetchError) as error:
            normalize_url(raw)
        assert error.value.code == "invalid_url"

    @pytest.mark.parametrize(
        "address",
        [
            "127.0.0.1",
            "10.1.2.3",
            "172.16.0.1",
            "192.168.1.1",
            "169.254.169.254",  # cloud metadata
            "100.64.0.1",  # carrier-grade NAT
            "0.0.0.0",
            "224.0.0.1",
            "::1",
            "fc00::1",
            "fe80::1",
            "::ffff:127.0.0.1",
        ],
    )
    def test_private_addresses(self, address: str) -> None:
        assert not is_public_address(address)

    @pytest.mark.parametrize("address", [PUBLIC_IP, "2606:4700:4700::1111"])
    def test_public_addresses(self, address: str) -> None:
        assert is_public_address(address)


class TestFetch:
    async def test_downloads_the_feed(self) -> None:
        network = FakeNetwork(http_response(headers={"ETag": '"v1"'}))

        feed = await fetch_ics(
            "webcal://calendar.example/feed.ics", network=network, resolver=resolver({})
        )

        assert feed.content == CALENDAR
        assert feed.etag == '"v1"'
        # The resolved public IP is dialled, not the name: no second DNS lookup to rebind.
        assert network.connected == [(PUBLIC_IP, 443)]
        assert b"GET /feed.ics" in network.requests[0]
        assert b"host: calendar.example" in network.requests[0].lower()

    async def test_unchanged_feed(self) -> None:
        network = FakeNetwork(http_response(304, b""))

        feed = await fetch_ics(
            "https://calendar.example/feed.ics",
            etag='"v1"',
            last_modified="Wed, 02 Dec 2026 10:00:00 GMT",
            network=network,
            resolver=resolver({}),
        )

        assert feed.content is None
        assert feed.etag == '"v1"'
        request = network.requests[0].lower()
        assert b'if-none-match: "v1"' in request
        assert b"if-modified-since: wed, 02 dec 2026" in request

    async def test_private_host_is_blocked(self) -> None:
        network = FakeNetwork(http_response())

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "http://intranet.example/cal.ics",
                network=network,
                resolver=resolver({"intranet.example": ["10.0.0.5"]}),
            )

        assert error.value.code == "blocked_address"
        assert network.connected == []

    async def test_host_with_one_private_address_is_blocked(self) -> None:
        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "http://mixed.example/cal.ics",
                network=FakeNetwork(http_response()),
                resolver=resolver({"mixed.example": [PUBLIC_IP, "127.0.0.1"]}),
            )

        assert error.value.code == "blocked_address"

    async def test_redirect_to_a_private_address_is_blocked(self) -> None:
        network = FakeNetwork(
            http_response(302, b"", {"Location": "http://169.254.169.254/latest/meta-data"})
        )

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "https://calendar.example/feed.ics", network=network, resolver=resolver({})
            )

        assert error.value.code == "blocked_address"
        assert network.connected == [(PUBLIC_IP, 443)]

    async def test_follows_a_public_redirect(self) -> None:
        network = FakeNetwork(
            http_response(301, b"", {"Location": "/v2/feed.ics"}),
            http_response(),
        )

        feed = await fetch_ics(
            "https://calendar.example/feed.ics", network=network, resolver=resolver({})
        )

        assert feed.content == CALENDAR
        assert b"GET /v2/feed.ics" in network.requests[1]

    async def test_too_many_redirects(self) -> None:
        loop = http_response(302, b"", {"Location": "/again"})
        network = FakeNetwork(*[loop] * 5)

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics("https://calendar.example/", network=network, resolver=resolver({}))

        assert error.value.code == "too_many_redirects"

    async def test_http_error(self) -> None:
        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "https://calendar.example/feed.ics",
                network=FakeNetwork(http_response(404, b"Not found")),
                resolver=resolver({}),
            )

        assert error.value.code == "http_status"
        assert error.value.status == 404

    async def test_declared_size_over_the_limit(self) -> None:
        response = http_response(body=b"x")
        response[0] = response[0].replace(
            b"Content-Length: 1", f"Content-Length: {MAX_ICS_BYTES + 1}".encode()
        )

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "https://calendar.example/feed.ics",
                network=FakeNetwork(response),
                resolver=resolver({}),
            )

        assert error.value.code == "too_large"

    async def test_streamed_size_over_the_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(ics_fetch, "MAX_ICS_BYTES", 10)

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "https://calendar.example/feed.ics",
                network=FakeNetwork(http_response(body=b"x" * 11)),
                resolver=resolver({}),
            )

        assert error.value.code == "too_large"

    async def test_slow_server_times_out(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(ics_fetch, "TOTAL_TIMEOUT_SECONDS", 0.05)

        async def slow(host: str, port: int) -> list[str]:
            await asyncio.sleep(1)
            return [PUBLIC_IP]

        with pytest.raises(IcsFetchError) as error:
            await fetch_ics(
                "https://calendar.example/feed.ics", network=FakeNetwork(), resolver=slow
            )

        assert error.value.code == "timeout"

    async def test_unknown_host(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def unknown(*args: object, **kwargs: object) -> None:
            raise socket.gaierror(socket.EAI_NONAME, "Host not found")

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", unknown)
        with pytest.raises(IcsFetchError) as error:
            await ics_fetch.resolve("does-not-exist.invalid", 443)

        assert error.value.code == "unreachable"


async def test_certificate_problem_is_reported_as_such() -> None:
    network = FakeNetwork(http_response())
    network.bad_certificate = True

    with pytest.raises(IcsFetchError) as error:
        await fetch_ics("https://calendar.example/feed.ics", network=network, resolver=resolver({}))

    assert error.value.code == "tls_error"


def test_root_certificates_do_not_depend_on_the_system() -> None:
    # A python.org build on macOS has an empty system store; certifi always has roots.
    assert len(ics_fetch.tls_context().get_ca_certs()) > 100
