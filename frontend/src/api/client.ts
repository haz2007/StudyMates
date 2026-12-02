import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Session handling. The access token lives 15 minutes in an httpOnly cookie, so the
 * browser sends it and JavaScript never sees it. When it expires the API answers 401:
 * we call /api/auth/refresh once (the refresh cookie gets rotated) and repeat the
 * original request. Parallel 401s share one refresh call.
 */

let refreshing: Promise<boolean> | null = null;
let onSessionExpired: () => void = () => {};

/** Called when the refresh token is gone too: the person has to log in again. */
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler;
}

function refreshSession(): Promise<boolean> {
  refreshing ??= globalThis
    .fetch("/api/auth/refresh", { method: "POST", credentials: "same-origin" })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

// Login answers 401 for a wrong password, refresh and logout manage cookies themselves.
function canRetryAfterRefresh(request: Request): boolean {
  return !new URL(request.url).pathname.startsWith("/api/auth/");
}

export async function fetchWithRefresh(
  request: Request,
  init?: RequestInit,
): Promise<Response> {
  // The body can be read only once: keep a copy for the retry.
  const retry = canRetryAfterRefresh(request) ? request.clone() : null;
  // Resolve fetch on every call (not once at import), so tests can stub it.
  const response = await globalThis.fetch(request, init);
  if (response.status !== 401 || !retry) return response;

  if (await refreshSession()) return globalThis.fetch(retry, init);
  onSessionExpired();
  return response;
}

/**
 * Typed API client. Types come from the backend OpenAPI schema (`npm run api:types`),
 * so a renamed field on the backend becomes a compile error here.
 */
export const api = createClient<paths>({
  // Same origin: Vite proxies /api to the backend in development.
  baseUrl: window.location.origin,
  credentials: "same-origin",
  fetch: fetchWithRefresh,
});
