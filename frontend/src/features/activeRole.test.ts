import { afterEach, describe, expect, it, vi } from "vitest";

import { preferredRole, rememberRole } from "./activeRole";

describe("active role", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("opens the remembered role", () => {
    rememberRole("parent");
    expect(preferredRole(["tutor", "parent"])).toBe("parent");
  });

  it("falls back to the first role the user still has", () => {
    rememberRole("parent");
    expect(preferredRole(["student"])).toBe("student");
    expect(preferredRole([])).toBeNull();
  });

  it("ignores garbage and unavailable storage", () => {
    localStorage.setItem("studymates.activeRole", "admin");
    expect(preferredRole(["tutor"])).toBe("tutor");

    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });
    expect(preferredRole(["student", "tutor"])).toBe("student");
    expect(() => rememberRole("tutor")).not.toThrow();
  });
});
