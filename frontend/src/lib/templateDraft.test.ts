import { describe, expect, it } from "vitest";

import type { SourceOut } from "@/api/types";

import {
  draftOf,
  emptyDraft,
  newBreak,
  newEntry,
  parseDraft,
} from "./templateDraft";

describe("template draft", () => {
  it("builds the request: empty anchor means the first week of the term", () => {
    const draft = {
      ...emptyDraft(),
      term_start: "2026-09-01",
      term_end: "2026-12-30",
      entries: [{ ...newEntry(2), title: " Физика ", weeks: "odd" as const }],
    };

    const result = parseDraft(draft);

    expect(result.errors).toBeUndefined();
    expect(result.body).toEqual({
      name: "Пары",
      term_start: "2026-09-01",
      term_end: "2026-12-30",
      parity_anchor: null,
      entries: [
        {
          id: null,
          weekday: 2,
          starts_at: "09:00",
          ends_at: "10:30",
          weeks: "odd",
          title: "Физика",
          place_id: null,
          online: false,
        },
      ],
      breaks: [],
    });
  });

  it("points at every row with a problem", () => {
    const entry = { ...newEntry(), title: "Химия", ends_at: "08:00" };
    const pause = {
      ...newBreak(),
      start_date: "2026-11-10",
      end_date: "2026-11-01",
    };
    const draft = {
      ...emptyDraft(),
      name: " ",
      term_start: "2026-12-30",
      term_end: "2026-09-01",
      entries: [entry],
      breaks: [pause],
    };

    const { errors } = parseDraft(draft);

    expect(errors).toEqual({
      name: "Введите название.",
      term: "Семестр не может закончиться раньше, чем начался.",
      entries: { [entry.key]: "Пара должна закончиться позже, чем началась." },
      breaks: { [pause.key]: "Перерыв не может закончиться раньше начала." },
    });
  });

  it("keeps the ids of saved classes", () => {
    const source = {
      name: "Пары",
      term_start: "2026-09-01",
      term_end: "2026-12-30",
      parity_anchor: "2026-09-01",
      entries: [
        {
          id: "entry-1",
          weekday: 0,
          starts_at: "09:00:00",
          ends_at: "10:30:00",
          weeks: "every",
          title: "Матанализ",
          place_id: null,
          online: true,
        },
      ],
      breaks: [],
    } as unknown as SourceOut;

    const draft = draftOf(source);
    const result = parseDraft(draft);

    expect(draft.parity_anchor).toBe("");
    expect(draft.entries[0]?.starts_at).toBe("09:00");
    expect(result.body?.entries?.[0]?.id).toBe("entry-1");
    expect(result.body?.entries?.[0]?.online).toBe(true);
  });
});
