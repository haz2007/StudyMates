import type { SourceOut, TemplateIn, WeekParity } from "@/api/types";

import { timeInput } from "./schedule";

export type EntryDraft = {
  /** Local key for React; `id` is the saved entry's id, kept so its classes update. */
  key: string;
  id?: string;
  weekday: number;
  starts_at: string;
  ends_at: string;
  weeks: WeekParity;
  title: string;
  place_id: string;
  /** Held online: no travel to it. */
  online: boolean;
};

export type BreakDraft = {
  key: string;
  start_date: string;
  end_date: string;
  title: string;
};

export type TemplateDraft = {
  name: string;
  term_start: string;
  term_end: string;
  parity_anchor: string;
  entries: EntryDraft[];
  breaks: BreakDraft[];
};

export type DraftErrors = {
  name?: string;
  term?: string;
  entries?: Record<string, string>;
  breaks?: Record<string, string>;
};

let counter = 0;
export const newKey = () => `row-${++counter}`;

export function newEntry(weekday = 0): EntryDraft {
  return {
    key: newKey(),
    weekday,
    starts_at: "09:00",
    ends_at: "10:30",
    weeks: "every",
    title: "",
    place_id: "",
    online: false,
  };
}

export function newBreak(): BreakDraft {
  return { key: newKey(), start_date: "", end_date: "", title: "" };
}

export function emptyDraft(): TemplateDraft {
  return {
    name: "Пары",
    term_start: "",
    term_end: "",
    parity_anchor: "",
    entries: [newEntry()],
    breaks: [],
  };
}

export function draftOf(source: SourceOut): TemplateDraft {
  return {
    name: source.name,
    term_start: source.term_start ?? "",
    term_end: source.term_end ?? "",
    parity_anchor:
      source.parity_anchor && source.parity_anchor !== source.term_start
        ? source.parity_anchor
        : "",
    entries: source.entries.map((entry) => ({
      key: newKey(),
      id: entry.id,
      weekday: entry.weekday,
      starts_at: timeInput(entry.starts_at),
      ends_at: timeInput(entry.ends_at),
      weeks: entry.weeks,
      title: entry.title,
      place_id: entry.place_id ?? "",
      online: entry.online,
    })),
    breaks: source.breaks.map((pause) => ({
      key: newKey(),
      start_date: pause.start_date,
      end_date: pause.end_date,
      title: pause.title,
    })),
  };
}

/** Checks the draft; returns the request body, or the errors to show. */
export type ParsedDraft =
  | { body: TemplateIn & { name: string }; errors?: undefined }
  | { body?: undefined; errors: DraftErrors };

export function parseDraft(draft: TemplateDraft): ParsedDraft {
  const errors: DraftErrors = {};
  if (!draft.name.trim()) errors.name = "Введите название.";
  if (!draft.term_start || !draft.term_end) {
    errors.term = "Укажите начало и конец семестра.";
  } else if (draft.term_end < draft.term_start) {
    errors.term = "Семестр не может закончиться раньше, чем начался.";
  }

  const entryErrors: Record<string, string> = {};
  for (const entry of draft.entries) {
    if (!entry.title.trim()) entryErrors[entry.key] = "Введите название пары.";
    else if (!entry.starts_at || !entry.ends_at) {
      entryErrors[entry.key] = "Укажите время.";
    } else if (entry.ends_at <= entry.starts_at) {
      entryErrors[entry.key] = "Пара должна закончиться позже, чем началась.";
    }
  }
  const breakErrors: Record<string, string> = {};
  for (const pause of draft.breaks) {
    if (!pause.start_date || !pause.end_date) {
      breakErrors[pause.key] = "Укажите даты.";
    } else if (pause.end_date < pause.start_date) {
      breakErrors[pause.key] = "Перерыв не может закончиться раньше начала.";
    }
  }
  if (Object.keys(entryErrors).length) errors.entries = entryErrors;
  if (Object.keys(breakErrors).length) errors.breaks = breakErrors;
  if (Object.keys(errors).length) return { errors };

  return {
    body: {
      name: draft.name.trim(),
      term_start: draft.term_start,
      term_end: draft.term_end,
      parity_anchor: draft.parity_anchor || null,
      entries: draft.entries.map((entry) => ({
        id: entry.id ?? null,
        weekday: entry.weekday,
        starts_at: entry.starts_at,
        ends_at: entry.ends_at,
        weeks: entry.weeks,
        title: entry.title.trim(),
        place_id: entry.place_id || null,
        online: entry.online,
      })),
      breaks: draft.breaks.map((pause) => ({
        start_date: pause.start_date,
        end_date: pause.end_date,
        title: pause.title.trim(),
      })),
    },
  };
}
