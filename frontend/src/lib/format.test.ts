import { describe, expect, it } from "vitest";

import { formatDate, formatDuration, plural } from "./format";
import { parseSubjects } from "./subjects";
import { parseTerms } from "./terms";

describe("plural", () => {
  const forms: [string, string, string] = ["минута", "минуты", "минут"];

  it.each([
    [1, "минута"],
    [21, "минута"],
    [2, "минуты"],
    [34, "минуты"],
    [5, "минут"],
    [11, "минут"],
    [12, "минут"],
    [111, "минут"],
    [0, "минут"],
  ])("%i %s", (n, word) => {
    expect(plural(n, forms)).toBe(word);
  });

  it("formats durations", () => {
    expect(formatDuration(45)).toBe("45 минут");
    expect(formatDuration(91)).toBe("91 минута");
  });
});

describe("formatDate", () => {
  it("does not shift a calendar date by the time zone", () => {
    expect(formatDate("2008-04-01")).toBe("1 апреля 2008 г.");
  });
});

describe("parseSubjects", () => {
  it("splits, trims and removes duplicates", () => {
    expect(parseSubjects(" Математика, физика ,, математика ")).toEqual([
      "Математика",
      "физика",
    ]);
    expect(parseSubjects("")).toEqual([]);
  });
});

describe("parseTerms", () => {
  it("turns a draft into API terms", () => {
    const result = parseTerms({
      subject: " Физика ",
      price: "1 200,50",
      duration: "90",
      format: "offline",
    });
    expect(result.terms).toEqual({
      subject: "Физика",
      price_kopecks: 120_050,
      duration_minutes: 90,
      format: "offline",
    });
  });

  it("reports every invalid field", () => {
    const result = parseTerms({
      subject: "",
      price: "дорого",
      duration: "5",
      format: "online",
    });
    expect(Object.keys(result.errors ?? {}).sort()).toEqual([
      "duration",
      "price",
      "subject",
    ]);
  });
});
