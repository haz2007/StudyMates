import { describe, expect, it } from "vitest";

import {
  classColors,
  NEUTRAL,
  SUBJECT_COLORS,
  subjectColors,
} from "./calendarColors";

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const channel = parseInt(hex.slice(at, at + 2), 16) / 255;
    return channel <= 0.03928
      ? channel / 12.92
      : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

describe("subject colours", () => {
  it("are dark enough for white text and all different", () => {
    for (const color of [...SUBJECT_COLORS, NEUTRAL]) {
      // WCAG contrast of white text on the colour.
      expect(1.05 / (luminance(color) + 0.05)).toBeGreaterThanOrEqual(4.5);
    }
    expect(new Set(SUBJECT_COLORS).size).toBe(SUBJECT_COLORS.length);
  });

  it("give every subject of a calendar its own colour", () => {
    const subjects = Array.from({ length: 12 }, (_, i) => `Предмет ${i + 1}`);
    const colorOf = subjectColors(subjects);
    expect(new Set(subjects.map(colorOf)).size).toBe(12);
  });

  it("keep a subject's colour whatever the case, spaces or order", () => {
    const colorOf = subjectColors(["Физика", "Матанализ"]);
    const again = subjectColors(["  матанализ ", "Физика"]);
    expect(colorOf("Матанализ")).toBe(again("МАТАНАЛИЗ"));
    // A title the list does not know still gets the same colour every time.
    expect(colorOf("Химия")).toBe(again("Химия"));
    expect(colorOf("")).toBe(NEUTRAL);
    expect(colorOf(null)).toBe(NEUTRAL);
  });

  it("draw an online class hollow in its colour", () => {
    expect(classColors("#2f64c8", false)).toEqual({
      backgroundColor: "#2f64c8",
      borderColor: "#2f64c8",
      textColor: "#ffffff",
    });
    expect(classColors("#2f64c8", true)).toMatchObject({
      borderColor: "#2f64c8",
      textColor: "#2f64c8",
      classNames: ["sm-online"],
    });
  });
});
