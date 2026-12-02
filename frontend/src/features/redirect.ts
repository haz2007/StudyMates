/**
 * Where to go after logging in. Only paths inside the app are allowed, so a crafted
 * link like /login?next=https://evil.example cannot send someone to another site.
 */
export function safeNext(
  value: string | null | undefined,
  fallback = "/app",
): string {
  if (
    !value ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    value.includes("\\")
  ) {
    return fallback;
  }
  return value;
}

export function withNext(
  path: string,
  next: string | null | undefined,
): string {
  return next ? `${path}?next=${encodeURIComponent(next)}` : path;
}
