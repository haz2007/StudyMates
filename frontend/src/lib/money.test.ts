import { describe, expect, it } from "vitest";

import { formatRubles, kopecksToInput, parseRubles } from "./money";

const spaces = (value: string) => value.replace(/\s/g, " ");

describe("formatRubles", () => {
  it("shows whole rubles without kopecks", () => {
    expect(spaces(formatRubles(150_000))).toBe("1 500 ₽");
    expect(spaces(formatRubles(0))).toBe("0 ₽");
  });

  it("keeps kopecks when there are any", () => {
    expect(spaces(formatRubles(150_050))).toBe("1 500,5 ₽");
    expect(spaces(formatRubles(99))).toBe("0,99 ₽");
  });
});

describe("kopecksToInput", () => {
  it.each([
    [150_000, "1500"],
    [150_050, "1500.50"],
    [5, "0.05"],
  ])("%i → %s", (kopecks, input) => {
    expect(kopecksToInput(kopecks)).toBe(input);
  });
});

describe("parseRubles", () => {
  it.each([
    ["1500", 150_000],
    ["1 500", 150_000],
    ["1 500 ₽", 150_000],
    ["1500,5", 150_050],
    ["1500.05", 150_005],
    ["0.29", 29],
    ["0", 0],
    ["100000", 10_000_000],
  ])("%s → %i kopecks", (input, kopecks) => {
    expect(parseRubles(input)).toBe(kopecks);
  });

  it.each(["", "abc", "-100", "1.234", "1,2,3", "100000.01", "1e3"])(
    "rejects %s",
    (input) => {
      expect(parseRubles(input)).toBeNull();
    },
  );

  it("round-trips with kopecksToInput", () => {
    for (const kopecks of [0, 1, 99, 100, 150_050, 9_999_999]) {
      expect(parseRubles(kopecksToInput(kopecks))).toBe(kopecks);
    }
  });
});
