import { describe, expect, it } from "vitest";

import { byDay, slotStarts } from "./lessons";

const at = (hour: number, minute = 0) =>
  new Date(Date.UTC(2026, 11, 7, hour, minute)).toISOString();

describe("slot starts", () => {
  it("puts every start on the grid where the lesson still fits", () => {
    const starts = slotStarts(
      [{ start: at(10, 10), end: at(12) }],
      60,
      30,
      0,
    ).map((date) => date.toISOString());

    expect(starts).toEqual([at(10, 30), at(11)]);
  });

  it("leaves out what has already begun", () => {
    const starts = slotStarts(
      [{ start: at(10), end: at(13) }],
      60,
      60,
      Date.parse(at(10, 30)),
    );

    expect(starts.map((date) => date.toISOString())).toEqual([at(11), at(12)]);
  });

  it("groups starts by day", () => {
    const days = byDay([new Date(at(10)), new Date(at(11))]);

    expect(days).toHaveLength(1);
    expect(days[0]![1]).toHaveLength(2);
  });
});
