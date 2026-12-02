import { afterEach, describe, expect, it, vi } from "vitest";

import { apiError, mockApi } from "@/test/api";

import { api, setSessionExpiredHandler } from "./client";

describe("fetchWithRefresh", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setSessionExpiredHandler(() => {});
  });

  it("refreshes an expired session and repeats the request with its body", async () => {
    let fresh = false;
    const { calls } = mockApi({
      "PATCH /api/me": () =>
        fresh
          ? { body: { full_name: "Новое имя" } }
          : { status: 401, body: apiError("not_authenticated") },
      "POST /api/auth/refresh": () => {
        fresh = true;
        return { status: 204 };
      },
    });

    const { data } = await api.PATCH("/api/me", {
      body: { full_name: "Новое имя" },
    });

    expect(data).toEqual({ full_name: "Новое имя" });
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      "PATCH /api/me",
      "POST /api/auth/refresh",
      "PATCH /api/me",
    ]);
    expect(calls[2]?.body).toEqual({ full_name: "Новое имя" });
  });

  it("shares one refresh between parallel requests", async () => {
    let fresh = false;
    const { calls } = mockApi({
      "GET /api/me": () =>
        fresh
          ? { body: {} }
          : { status: 401, body: apiError("not_authenticated") },
      "GET /api/children": () =>
        fresh
          ? { body: [] }
          : { status: 401, body: apiError("not_authenticated") },
      "POST /api/auth/refresh": () => {
        fresh = true;
        return { status: 204 };
      },
    });

    await Promise.all([api.GET("/api/me"), api.GET("/api/children")]);

    expect(
      calls.filter((call) => call.path === "/api/auth/refresh"),
    ).toHaveLength(1);
  });

  it("does not refresh on a wrong password", async () => {
    const { calls } = mockApi({
      "POST /api/auth/login": {
        status: 401,
        body: apiError("invalid_credentials"),
      },
    });

    const { response } = await api.POST("/api/auth/login", {
      body: { email: "a@example.com", password: "wrong password" },
    });

    expect(response.status).toBe(401);
    expect(calls).toHaveLength(1);
  });

  it("reports an ended session when the refresh fails", async () => {
    const expired = vi.fn();
    setSessionExpiredHandler(expired);
    mockApi({
      "GET /api/children": { status: 401, body: apiError("not_authenticated") },
      "POST /api/auth/refresh": {
        status: 401,
        body: apiError("invalid_refresh_token"),
      },
    });

    const { response } = await api.GET("/api/children");

    expect(response.status).toBe(401);
    expect(expired).toHaveBeenCalledOnce();
  });
});
