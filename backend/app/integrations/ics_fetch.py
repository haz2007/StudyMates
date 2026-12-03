"""Download an iCalendar feed from a link the user gave us, safely.

The link is user input, so the server must not become a proxy into its own network
(SSRF): only http/https (and webcal, which is https), every connection goes to a public
IP address checked at connect time (so DNS rebinding and redirects to 127.0.0.1 or the
cloud metadata address do not get through), the body is capped and the whole download
has a deadline. Conditional requests (ETag, Last-Modified) avoid downloading an
unchanged feed again.
"""

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import certifi
import httpcore
import structlog

MAX_ICS_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
TOTAL_TIMEOUT_SECONDS = 20.0
_TIMEOUTS = {"connect": 5.0, "read": 10.0, "write": 5.0, "pool": 5.0}
_REDIRECTS = {301, 302, 303, 307, 308}
USER_AGENT = "StudyMates calendar sync"

logger = structlog.get_logger(__name__)

Resolver = Callable[[str, int], Awaitable[list[str]]]


class IcsFetchError(Exception):
    """`code` is stored on the source and shown to the user (see the frontend messages)."""

    def __init__(self, code: str, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class FetchedFeed:
    content: bytes | None
    """None: the feed has not changed since the ETag / Last-Modified we sent."""
    etag: str | None
    last_modified: str | None


def normalize_url(raw: str) -> str:
    url = raw.strip()
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme == "webcal":
        scheme = "https"
    if scheme not in {"http", "https"} or not parts.hostname:
        raise IcsFetchError("invalid_url", "Use an http, https or webcal link")
    if parts.username or parts.password:
        raise IcsFetchError("invalid_url", "Links with a login and password are not supported")
    try:
        parts.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError as error:
        raise IcsFetchError("invalid_url", "The link has an invalid port") from error
    return urlunsplit((scheme, parts.netloc, parts.path or "/", parts.query, ""))


def is_public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def resolve(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise IcsFetchError("unreachable", "The calendar host was not found") from error
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


class PublicOnlyBackend(httpcore.AsyncNetworkBackend):
    """Connects only to public addresses: resolves the host itself and dials the IP.

    TLS still verifies the certificate against the host name (httpcore passes it as SNI).
    """

    def __init__(
        self, inner: httpcore.AsyncNetworkBackend | None = None, resolver: Resolver = resolve
    ) -> None:
        self._inner = inner or httpcore.AnyIOBackend()
        self._resolve = resolver

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 - httpcore's interface
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        addresses = await self._resolve(host, port)
        if not addresses:
            raise IcsFetchError("unreachable", "The calendar host was not found")
        if not all(is_public_address(address) for address in addresses):
            raise IcsFetchError("blocked_address", "Links to private networks are not allowed")
        return await self._inner.connect_tcp(
            addresses[0],
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,  # noqa: ASYNC109 - httpcore's interface
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise IcsFetchError("blocked_address", "Local sockets are not allowed")

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


def _header(response: httpcore.Response, name: bytes) -> str | None:
    for key, value in response.headers:
        if key.lower() == name:
            return value.decode("latin-1").strip() or None
    return None


async def _read_limited(response: httpcore.Response) -> bytes:
    length = _header(response, b"content-length")
    if length is not None and length.isdigit() and int(length) > MAX_ICS_BYTES:
        raise IcsFetchError("too_large", "The calendar is larger than 5 MB")
    body = bytearray()
    async for chunk in response.aiter_stream():
        body.extend(chunk)
        if len(body) > MAX_ICS_BYTES:
            raise IcsFetchError("too_large", "The calendar is larger than 5 MB")
    return bytes(body)


async def _fetch(
    pool: httpcore.AsyncConnectionPool,
    url: str,
    etag: str | None,
    last_modified: str | None,
) -> FetchedFeed:
    headers = [("User-Agent", USER_AGENT), ("Accept", "text/calendar, */*;q=0.5")]
    if etag:
        headers.append(("If-None-Match", etag))
    if last_modified:
        headers.append(("If-Modified-Since", last_modified))

    for _ in range(MAX_REDIRECTS + 1):
        async with pool.stream(
            "GET", url, headers=headers, extensions={"timeout": _TIMEOUTS}
        ) as response:
            if response.status in _REDIRECTS:
                location = _header(response, b"location")
                if location is None:
                    raise IcsFetchError("http_status", "Redirect without a target", status=502)
                url = normalize_url(urljoin(url, location))
                continue
            if response.status == 304:
                return FetchedFeed(content=None, etag=etag, last_modified=last_modified)
            if response.status != 200:
                raise IcsFetchError(
                    "http_status",
                    f"The calendar server answered {response.status}",
                    status=response.status,
                )
            content = await _read_limited(response)
            return FetchedFeed(
                content=content,
                etag=_header(response, b"etag"),
                last_modified=_header(response, b"last-modified"),
            )
    raise IcsFetchError("too_many_redirects", "The link redirects too many times")


async def fetch_ics(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    network: httpcore.AsyncNetworkBackend | None = None,
    resolver: Resolver = resolve,
) -> FetchedFeed:
    """GET the feed. Tests replace `network` and `resolver`; the address check stays."""
    url = normalize_url(url)
    pool = httpcore.AsyncConnectionPool(
        ssl_context=tls_context(),
        network_backend=PublicOnlyBackend(network, resolver),
        max_connections=1,
    )
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS), pool:
            return await _fetch(pool, url, etag, last_modified)
    except IcsFetchError:
        raise
    except (TimeoutError, httpcore.TimeoutException) as error:
        raise _failed(
            "timeout", "The calendar server did not answer in time", url, error
        ) from error
    except httpcore.UnsupportedProtocol as error:
        raise _failed("invalid_url", "Use an http, https or webcal link", url, error) from error
    except (httpcore.NetworkError, httpcore.ProtocolError, OSError) as error:
        if _is_tls_error(error):
            raise _failed(
                "tls_error", "The calendar server's certificate could not be verified", url, error
            ) from error
        raise _failed(
            "unreachable", "Could not connect to the calendar server", url, error
        ) from error


@lru_cache
def tls_context() -> ssl.SSLContext:
    """Root certificates from certifi: the same on every machine and in Docker, unlike
    the system store (a python.org build on macOS has none until a script is run)."""
    return ssl.create_default_context(cafile=certifi.where())


def _is_tls_error(error: BaseException) -> bool:
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, ssl.SSLError):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def _failed(code: str, message: str, url: str, error: BaseException) -> IcsFetchError:
    """The user sees the code; the log keeps the real cause. Only the host is logged:
    the rest of a feed link is often a private token."""
    logger.warning(
        "ics_fetch_failed",
        code=code,
        host=urlsplit(url).hostname,
        error=f"{type(error).__name__}: {error}",
    )
    return IcsFetchError(code, message)
