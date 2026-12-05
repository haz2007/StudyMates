import { describe, expect, it } from "vitest";

import type { AvailabilityOut, ReasonOut, ZoneKind } from "@/api/types";

import { shadeWeek } from "./shades";

const at = (hour: number) =>
  new Date(Date.UTC(2026, 11, 7, hour)).toISOString();

function reason(kind: ZoneKind, overrides: Partial<ReasonOut> = {}): ReasonOut {
  return {
    kind,
    side: "own",
    hard: true,
    weight: 0,
    rule_index: 0,
    title: null,
    ...overrides,
  };
}

function week(
  free: [number, number][],
  zones: [number, number, ReasonOut][],
): AvailabilityOut {
  return {
    timezone: "Europe/Moscow",
    duration_minutes: 60,
    format: "online",
    free: free.map(([start, end]) => ({ start: at(start), end: at(end) })),
    slots: [],
    zones: zones.map(([start, end, why]) => ({
      start: at(start),
      end: at(end),
      reason: why,
    })),
    truncated: false,
    explanation: null,
  };
}

describe("shadeWeek", () => {
  it("cuts overlapping zones into stretches with one shade each", () => {
    const past = reason("past", { side: null, rule_index: null });
    const hours = reason("working_hours");
    const travel = reason("travel", { rule_index: 1, title: "Матанализ" });
    const evening = reason("working_hours", { hard: false, weight: 2 });

    const segments = shadeWeek(
      week(
        [[10, 18]],
        [
          [0, 9, past],
          [0, 10, hours],
          [8, 11, travel],
          [16, 20, evening],
          [18, 24, hours],
        ],
      ),
    );

    expect(
      segments.map(({ start, end, shade }) => [start, end, shade]),
    ).toEqual([
      [at(0), at(9), "past"],
      [at(9), at(10), "closed"],
      [at(10), at(11), "closed"],
      [at(11), at(16), "free"],
      [at(16), at(18), "soft"],
      [at(18), at(24), "closed"],
    ]);
    // A stretch says every rule that closes it, once.
    expect(segments[1]!.reasons).toEqual([hours, travel]);
    expect(segments[2]!.reasons).toEqual([travel]);
    expect(segments[4]!.reasons).toEqual([evening]);
    // No stretch overlaps the next.
    for (let i = 1; i < segments.length; i += 1) {
      expect(segments[i]!.start >= segments[i - 1]!.end).toBe(true);
    }
  });

  it("leaves busy blocks to be drawn as blocks", () => {
    const segments = shadeWeek(
      week([[10, 12]], [[12, 13, reason("busy", { title: "Физика" })]]),
    );
    expect(segments).toEqual([
      { start: at(10), end: at(12), shade: "free", reasons: [] },
    ]);
  });
});
