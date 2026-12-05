import { describe, expect, it } from "vitest";

import type { ReasonOut } from "@/api/types";

import {
  addWindow,
  closeDay,
  copyDay,
  type DayWindow,
  draftErrors,
  newRule,
  openDay,
  reasonText,
  RULE_KINDS,
  toDrafts,
  toRules,
  type RuleDraft,
} from "./rules";

function reason(overrides: Partial<ReasonOut> = {}): ReasonOut {
  return {
    kind: "busy",
    side: "own",
    hard: true,
    weight: 0,
    rule_index: null,
    title: null,
    ...overrides,
  };
}

describe("rule drafts", () => {
  it("every kind has valid defaults", () => {
    const drafts = RULE_KINDS.map(newRule);
    expect(draftErrors(drafts)).toBeNull();
    expect(new Set(drafts.map((draft) => draft.key)).size).toBe(drafts.length);
  });

  it("round-trips through the API shape without editor keys", () => {
    const drafts = toDrafts([
      {
        id: "rule-1",
        kind: "working_hours",
        hard: true,
        weight: 1,
        windows: [{ weekday: 0, start: "10:00:00", end: "00:00:00" }],
      },
    ]);
    expect(drafts[0]).toMatchObject({
      windows: [{ weekday: 0, start: "10:00", end: "00:00" }],
    });
    expect(toRules(drafts)).toEqual([
      {
        id: "rule-1",
        kind: "working_hours",
        hard: true,
        weight: 1,
        windows: [{ weekday: 0, start: "10:00", end: "00:00" }],
      },
    ]);
  });

  it("finds what the API would reject", () => {
    const window = newRule("working_hours") as Extract<
      RuleDraft,
      { kind: "working_hours" }
    >;
    const late = {
      ...window,
      windows: [{ weekday: 0, start: "20:00", end: "10:00" }],
    };
    const midnight = {
      ...window,
      windows: [{ weekday: 0, start: "20:00", end: "00:00" }],
    };
    const limit = { ...newRule("daily_limit"), max_lessons: 0 } as RuleDraft;
    const buffer = { ...newRule("buffer"), minutes: Number.NaN } as RuleDraft;
    const dates = {
      ...newRule("days_off"),
      dates: [{ start: "2027-01-08", end: "2027-01-01", title: "" }],
    } as RuleDraft;

    const errors = draftErrors([late, midnight, limit, buffer, dates]);

    expect(errors).toEqual({
      [late.key]: expect.stringContaining("позже"),
      [limit.key]: "Лимит — от 1 до 20 занятий.",
      [buffer.key]: "От 0 до 300 минут.",
      [dates.key]: expect.stringContaining("раньше начала"),
    });
  });
});

describe("working hours by day", () => {
  const weekdays: DayWindow[] = [0, 1, 2, 3, 4].map((weekday) => ({
    weekday,
    start: "10:00",
    end: "20:00",
  }));

  it("opens a day with the hours of the day before it", () => {
    const friday: DayWindow[] = [
      { weekday: 4, start: "09:00", end: "13:00" },
      { weekday: 4, start: "15:00", end: "18:00" },
    ];
    expect(openDay(friday, 5)).toEqual([
      ...friday,
      { weekday: 5, start: "09:00", end: "13:00" },
      { weekday: 5, start: "15:00", end: "18:00" },
    ]);
    // Monday has no day before it: it takes the first working day.
    expect(openDay(friday, 0).slice(0, 2)).toEqual([
      { weekday: 0, start: "09:00", end: "13:00" },
      { weekday: 0, start: "15:00", end: "18:00" },
    ]);
    expect(openDay([], 6)).toEqual([
      { weekday: 6, start: "10:00", end: "20:00" },
    ]);
  });

  it("keeps the week in order and closes a day whole", () => {
    const week = openDay(weekdays, 6);
    expect(week.map((window) => window.weekday)).toEqual([0, 1, 2, 3, 4, 6]);
    expect(closeDay(addWindow(week, 2), 2).map((w) => w.weekday)).toEqual([
      0, 1, 3, 4, 6,
    ]);
  });

  it("adds a window after the last one of the day", () => {
    const morning: DayWindow[] = [{ weekday: 1, start: "08:00", end: "12:00" }];
    expect(addWindow(morning, 1)).toEqual([
      ...morning,
      { weekday: 1, start: "13:00", end: "15:00" },
    ]);
    const late: DayWindow[] = [{ weekday: 1, start: "18:00", end: "23:00" }];
    expect(addWindow(late, 1)[1]).toEqual({
      weekday: 1,
      start: "08:00",
      end: "10:00",
    });
    const evening: DayWindow[] = [{ weekday: 1, start: "12:00", end: "21:30" }];
    expect(addWindow(evening, 1)[1]).toMatchObject({
      start: "22:30",
      end: "00:00",
    });
  });

  it("copies one day's hours to every working day", () => {
    const week = addWindow(
      weekdays.map((window) =>
        window.weekday === 2 ? { ...window, end: "14:00" } : window,
      ),
      2,
    );
    const copied = copyDay(week, 2);
    expect(copied).toHaveLength(10);
    expect(copied.filter((window) => window.weekday === 4)).toEqual([
      { weekday: 4, start: "10:00", end: "14:00" },
      { weekday: 4, start: "15:00", end: "17:00" },
    ]);
  });
});

describe("reasonText", () => {
  it("names the class and the rule", () => {
    expect(reasonText(reason({ title: "Матанализ" }), null)).toBe(
      "Занято: «Матанализ»",
    );
    expect(reasonText(reason({ kind: "buffer", rule_index: 1 }), null)).toBe(
      "Буфер после занятости (правило 2)",
    );
    expect(
      reasonText(reason({ kind: "days_off", title: "Отпуск" }), null),
    ).toBe("Выходной: Отпуск");
    expect(
      reasonText(
        reason({ kind: "travel", title: "Матанализ", rule_index: 0 }),
        null,
      ),
    ).toBe("Дорога: «Матанализ» (правило 1)");
  });

  it("says whose it is when a student is in the picture", () => {
    expect(
      reasonText(reason({ side: "partner", title: "Физика" }), "Иван"),
    ).toBe("У ученика Иван: занято: «Физика»");
    expect(
      reasonText(
        reason({
          kind: "working_hours",
          hard: false,
          weight: 3,
          rule_index: 0,
        }),
        "Иван",
      ),
    ).toBe("У вас: вне рабочих часов (правило 1), −3");
    expect(reasonText(reason({ kind: "past", side: null }), "Иван")).toBe(
      "Время уже прошло",
    );
  });
});
