/** Mirrors the backend limits, so most mistakes are caught before a request. */
export const MIN_PASSWORD_LENGTH = 8;
export const MAX_PASSWORD_LENGTH = 128;

export function passwordError(password: string): string | undefined {
  return password.length < MIN_PASSWORD_LENGTH
    ? `Минимум ${MIN_PASSWORD_LENGTH} символов.`
    : undefined;
}

export function emailError(email: string): string | undefined {
  return /^\S+@\S+\.\S+$/.test(email.trim()) ? undefined : "Проверьте email.";
}
