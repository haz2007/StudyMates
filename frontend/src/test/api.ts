import { vi } from "vitest";

import type { Me } from "@/api/types";

export type Reply = { status?: number; body?: unknown };
type Handler = Reply | ((body: unknown) => Reply);
export type Call = { method: string; path: string; body: unknown };

/**
 * A fake backend: "METHOD /path" → reply. Every request is recorded in `calls`,
 * unknown routes answer 404 so a forgotten handler fails loudly.
 */
export function mockApi(handlers: Record<string, Handler>) {
  const calls: Call[] = [];
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const request =
        input instanceof Request
          ? input
          : new Request(new URL(String(input), window.location.origin), init);
      const path = new URL(request.url).pathname;
      const text = await request.text();
      const body: unknown = text ? JSON.parse(text) : undefined;
      calls.push({ method: request.method, path, body });

      const handler = handlers[`${request.method} ${path}`];
      const reply: Reply = !handler
        ? { status: 404, body: apiError("not_found", path) }
        : typeof handler === "function"
          ? handler(body)
          : handler;
      const status = reply.status ?? 200;
      return status === 204
        ? new Response(null, { status })
        : Response.json(reply.body ?? null, { status });
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export function apiError(code: string, message = code) {
  return { error: { code, message, details: null } };
}

/** A guest: no access cookie and no refresh cookie. */
export const GUEST: Record<string, Reply> = {
  "GET /api/me": { status: 401, body: apiError("not_authenticated") },
  "POST /api/auth/refresh": {
    status: 401,
    body: apiError("invalid_refresh_token"),
  },
};

export function makeMe(overrides: Partial<Me> = {}): Me {
  return {
    id: "user-1",
    email: "anna@example.com",
    full_name: "Анна Петрова",
    timezone: "Europe/Moscow",
    roles: ["tutor"],
    tutor: {
      subjects: ["Математика"],
      auto_confirm: false,
      late_cancel_hours: 24,
    },
    student: null,
    ...overrides,
  };
}
