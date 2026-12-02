import { describe, expect, it } from "vitest";

import { safeNext, withNext } from "./redirect";

describe("safeNext", () => {
  it("keeps paths inside the app", () => {
    expect(safeNext("/invite/abc")).toBe("/invite/abc");
    expect(safeNext("/app/tutor?tab=1")).toBe("/app/tutor?tab=1");
  });

  it.each([
    null,
    "",
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "app",
  ])("rejects %s", (value) => {
    expect(safeNext(value)).toBe("/app");
  });
});

describe("withNext", () => {
  it("encodes the target", () => {
    expect(withNext("/login", "/invite/a b")).toBe(
      "/login?next=%2Finvite%2Fa%20b",
    );
    expect(withNext("/login", null)).toBe("/login");
  });
});
