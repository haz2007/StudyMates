import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Typed API client. Types come from the backend OpenAPI schema (`npm run api:types`),
 * so a renamed field on the backend becomes a compile error here.
 */
export const api = createClient<paths>({
  // Same origin: Vite proxies /api to the backend in development.
  baseUrl: window.location.origin,
  // Resolve fetch on every call (not once at import), so tests can stub it.
  fetch: (request) => globalThis.fetch(request),
});
