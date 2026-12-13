import { useLocation } from "react-router";

import { safeNext } from "./redirect";

export function useReturnState() {
  const { pathname, search, hash } = useLocation();
  return { returnTo: `${pathname}${search}${hash}` };
}

export function useReturnTo(fallback: string) {
  const { pathname, state } = useLocation();
  const candidate: unknown = state?.returnTo;
  const to = typeof candidate === "string" ? safeNext(candidate, "") : "";
  const path = to.split(/[?#]/, 1)[0];
  return to &&
    path !== pathname &&
    (path === "/app" || path?.startsWith("/app/"))
    ? { to, contextual: true }
    : { to: fallback, contextual: false };
}
