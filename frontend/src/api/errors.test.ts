import { describe, expect, it } from "vitest";

import { ApiError, errorMessage, invalidFields } from "./errors";

describe("API errors", () => {
  it("translates known codes and falls back for unknown ones", () => {
    expect(errorMessage(new ApiError(409, "email_taken", "taken"))).toBe(
      "Этот email уже зарегистрирован. Попробуйте войти.",
    );
    expect(errorMessage(new ApiError(500, "internal_error", "boom"))).toBe(
      "Что-то пошло не так. Попробуйте ещё раз.",
    );
    expect(errorMessage(new TypeError("Failed to fetch"))).toMatch(
      /^Сервер недоступен/,
    );
  });

  it("lists the fields a 422 answer rejected", () => {
    const error = new ApiError(422, "validation_error", "invalid", [
      { loc: ["body", "email"], msg: "bad" },
      { loc: ["body", "password"], msg: "short" },
    ]);
    expect(invalidFields(error)).toEqual(new Set(["email", "password"]));
    expect(invalidFields(new Error("x"))).toEqual(new Set());
  });
});
