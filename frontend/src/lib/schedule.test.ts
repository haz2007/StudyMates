import { describe, expect, it } from "vitest";

import {
  changesSummary,
  ICS_ERROR_MESSAGES,
  syncErrorMessage,
  timeInput,
} from "./schedule";

describe("schedule helpers", () => {
  it("summarises what a sync changed", () => {
    expect(
      changesSummary({
        added: 3,
        updated: 1,
        removed: 0,
        skipped: 2,
        truncated: false,
      }),
    ).toBe("добавлено 3, изменено 1");
    expect(
      changesSummary({
        added: 0,
        updated: 0,
        removed: 0,
        skipped: 0,
        truncated: false,
      }),
    ).toBe("без изменений");
  });

  it("explains sync errors in plain words", () => {
    expect(syncErrorMessage("timeout")).toBe(
      "Сервер календаря не ответил вовремя.",
    );
    expect(syncErrorMessage("something_new")).toBe(
      "Не удалось обновить календарь.",
    );
    expect(ICS_ERROR_MESSAGES.ics_blocked_address).toMatch(/внутренней сети/);
  });

  it("trims seconds for time inputs", () => {
    expect(timeInput("09:00:00")).toBe("09:00");
    expect(timeInput("18:30")).toBe("18:30");
  });
});
