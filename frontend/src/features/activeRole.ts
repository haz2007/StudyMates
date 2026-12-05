import type { Role } from "@/api/types";

/**
 * The active role is part of the URL (/app/tutor, /app/student, /app/parent), so a
 * link always opens the same screen. localStorage only remembers the last one, so the
 * home page (/app) lists its sections first. Storage can be unavailable (private
 * mode): never rely on it.
 */
const STORAGE_KEY = "studymates.activeRole";
export const ROLES: readonly Role[] = ["tutor", "student", "parent"];

export function isRole(value: unknown): value is Role {
  return typeof value === "string" && (ROLES as string[]).includes(value);
}

export function rememberRole(role: Role) {
  try {
    localStorage.setItem(STORAGE_KEY, role);
  } catch {
    // Not critical: next time the first role opens.
  }
}

/** The role to open: the remembered one if the user still has it, else the first. */
export function preferredRole(roles: readonly Role[]): Role | null {
  let stored: string | null = null;
  try {
    stored = localStorage.getItem(STORAGE_KEY);
  } catch {
    stored = null;
  }
  if (isRole(stored) && roles.includes(stored)) return stored;
  return roles[0] ?? null;
}
