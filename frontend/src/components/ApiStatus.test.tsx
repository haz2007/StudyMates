import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiStatus } from "./ApiStatus";

function renderWithQuery() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ApiStatus />
    </QueryClientProvider>,
  );
}

function mockFetch(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(body, { status })),
  );
}

describe("ApiStatus", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows that the server is up", async () => {
    mockFetch(200, {
      status: "ok",
      version: "0.1.0",
      checks: { database: "ok" },
    });
    renderWithQuery();
    expect(
      await screen.findByText("Сервер работает · v0.1.0"),
    ).toBeInTheDocument();
  });

  it("warns when the database is down", async () => {
    mockFetch(503, {
      status: "degraded",
      version: "0.1.0",
      checks: { database: "error" },
    });
    renderWithQuery();
    expect(
      await screen.findByText("Сервер работает, но база данных недоступна"),
    ).toBeInTheDocument();
  });

  it("reports an unreachable server", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    renderWithQuery();
    expect(await screen.findByText("Сервер недоступен")).toBeInTheDocument();
  });
});
