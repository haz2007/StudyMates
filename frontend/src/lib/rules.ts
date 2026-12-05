import type {
  ClassFilter,
  PlaceOut,
  ReasonOut,
  RuleIn,
  RuleKind,
  ZoneKind,
} from "@/api/types";

import { timeInput } from "./schedule";

/** A rule in the editor: what the API takes, plus a key for React. */
export type RuleDraft = RuleIn & { key: string };

export const RULE_KINDS: RuleKind[] = [
  "working_hours",
  "days_off",
  "buffer",
  "travel",
  "online_only",
  "daily_limit",
  "min_break",
];

export const RULE_LABELS: Record<RuleKind, string> = {
  working_hours: "Рабочие часы",
  days_off: "Выходные",
  buffer: "Буфер после занятости",
  travel: "Дорога до пар и обратно",
  online_only: "Дни только онлайн",
  daily_limit: "Лимит занятий в день",
  min_break: "Перерыв между занятиями",
};

export const RULE_HINTS: Record<RuleKind, string> = {
  working_hours:
    "Отметьте дни, когда можно заниматься, и часы. В неотмеченные дни занятий нет. В день можно несколько окон, например с перерывом; «до 00:00» — до полуночи.",
  days_off: "Дни недели и даты без занятий: отпуск, праздники.",
  buffer:
    "Сколько нужно после пары или другого дела, чтобы освободиться и передохнуть. Для каждого места — своё время.",
  travel:
    "Сколько добираться до пары и обратно: время закрыто до и после неё. Между онлайн-парой и онлайн-занятием ехать никуда не нужно — там дорога не считается.",
  online_only: "В эти дни очные занятия не назначаются.",
  daily_limit: "Сколько занятий в день максимум. Учитывает назначенные уроки.",
  min_break: "Минимальный перерыв между двумя занятиями.",
};

export const CLASS_FILTERS: { value: ClassFilter; label: string }[] = [
  { value: "any", label: "Для всех пар" },
  { value: "offline", label: "Только для очных" },
  { value: "online", label: "Только для онлайн" },
];

export const CLASS_FILTER_HINT =
  "Онлайн — пары с отметкой «Онлайн» в шаблоне и события календаря со ссылкой или словом «онлайн» в месте.";

let counter = 0;
const nextKey = () => `rule-${++counter}`;

const WEEKDAY_WINDOWS = [0, 1, 2, 3, 4].map((weekday) => ({
  weekday,
  start: "10:00",
  end: "20:00",
}));

/** A new rule with sensible values, ready to tweak. */
export function newRule(kind: RuleKind): RuleDraft {
  const common = { key: nextKey(), id: null, hard: true, weight: 1 };
  switch (kind) {
    case "working_hours":
      return { ...common, kind, windows: WEEKDAY_WINDOWS };
    case "days_off":
      return { ...common, kind, weekdays: [6], dates: [] };
    case "buffer":
      return { ...common, kind, minutes: 30, places: [], classes: "any" };
    case "travel":
      return { ...common, kind, minutes: 40, places: [], classes: "any" };
    case "online_only":
      return { ...common, kind, weekdays: [] };
    case "daily_limit":
      return { ...common, kind, max_lessons: 4 };
    case "min_break":
      return { ...common, kind, minutes: 15 };
  }
}

export type DayWindow = Extract<
  RuleIn,
  { kind: "working_hours" }
>["windows"][number];

/** Windows a day can have; the API takes 21 a week. */
export const MAX_DAY_WINDOWS = 3;

const DEFAULT_HOURS = { start: "10:00", end: "20:00" };

/** Windows by day, Monday first; windows of one day keep their order. */
function byDay(windows: DayWindow[]): DayWindow[] {
  return [...windows].sort((a, b) => a.weekday - b.weekday);
}

function workingDays(windows: DayWindow[]): number[] {
  return [...new Set(windows.map((window) => window.weekday))].sort(
    (a, b) => a - b,
  );
}

function hoursOf(windows: DayWindow[], weekday: number) {
  return windows
    .filter((window) => window.weekday === weekday)
    .map(({ start, end }) => ({ start, end }));
}

/** Opens a day with the hours of the nearest working day before it, or 10–20. */
export function openDay(windows: DayWindow[], weekday: number): DayWindow[] {
  const days = workingDays(windows);
  const source =
    days.filter((day) => day < weekday).at(-1) ??
    days.find((day) => day > weekday);
  const hours =
    source === undefined ? [DEFAULT_HOURS] : hoursOf(windows, source);
  return byDay([...windows, ...hours.map((h) => ({ weekday, ...h }))]);
}

export function closeDay(windows: DayWindow[], weekday: number): DayWindow[] {
  return windows.filter((window) => window.weekday !== weekday);
}

/** One more window in a day: from an hour after the last one ends, for two hours. */
export function addWindow(windows: DayWindow[], weekday: number): DayWindow[] {
  const last = windows.filter((window) => window.weekday === weekday).at(-1);
  const hours = last ? hoursAfter(last.end) : DEFAULT_HOURS;
  return byDay([...windows, { weekday, ...hours }]);
}

const DAY = 24 * 60;

function hoursAfter(end: string): { start: string; end: string } {
  const [hours = 0, minutes = 0] = end.split(":").map(Number);
  const start = (hours * 60 + minutes || DAY) + 60;
  if (start >= DAY) return { start: "08:00", end: "10:00" };
  return { start: clock(start), end: clock(Math.min(start + 120, DAY)) };
}

function clock(minutes: number): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(Math.floor(minutes / 60) % 24)}:${pad(minutes % 60)}`;
}

/** The hours of one day on every working day. */
export function copyDay(windows: DayWindow[], weekday: number): DayWindow[] {
  const hours = hoursOf(windows, weekday);
  return workingDays(windows).flatMap((day) =>
    hours.map((h) => ({ weekday: day, ...h })),
  );
}

/** Saved rules → editor drafts; times as "HH:MM" for <input type="time">. */
export function toDrafts(rules: RuleIn[]): RuleDraft[] {
  return rules.map((rule) => {
    const draft = { ...rule, key: nextKey() };
    if (draft.kind === "working_hours") {
      draft.windows = draft.windows.map((window) => ({
        ...window,
        start: timeInput(window.start),
        end: timeInput(window.end),
      }));
    }
    return draft;
  });
}

/** Drafts → the API body: without editor keys. */
export function toRules(drafts: RuleDraft[]): RuleIn[] {
  return drafts.map(({ key: _key, ...rule }) => rule as RuleIn);
}

/** Problems the API would reject, by rule key; null when the rules can be sent. */
export function draftErrors(
  drafts: RuleDraft[],
): Record<string, string> | null {
  const errors: Record<string, string> = {};
  for (const rule of drafts) {
    const error = ruleError(rule);
    if (error) errors[rule.key] = error;
  }
  return Object.keys(errors).length > 0 ? errors : null;
}

function ruleError(rule: RuleDraft): string | null {
  switch (rule.kind) {
    case "working_hours":
      for (const window of rule.windows) {
        if (!window.start || !window.end) return "Укажите начало и конец.";
        if (window.end !== "00:00" && window.end <= window.start) {
          return "Окно должно закончиться позже, чем началось (00:00 — до полуночи).";
        }
      }
      return null;
    case "days_off":
      for (const span of rule.dates ?? []) {
        if (!span.start || !span.end) return "Укажите обе даты.";
        if (span.end < span.start)
          return "Период не может закончиться раньше начала.";
      }
      return null;
    case "buffer":
    case "travel":
      return (
        minutesError(rule.minutes, 0, 300) ??
        rule.places
          ?.map((item) => minutesError(item.minutes, 0, 300))
          .find(Boolean) ??
        null
      );
    case "daily_limit":
      return minutesError(
        rule.max_lessons,
        1,
        20,
        "Лимит — от 1 до 20 занятий.",
      );
    case "min_break":
      return minutesError(rule.minutes, 5, 240);
    case "online_only":
      return null;
  }
}

function minutesError(
  value: number,
  min: number,
  max: number,
  message = `От ${min} до ${max} минут.`,
): string | null {
  return Number.isInteger(value) && value >= min && value <= max
    ? null
    : message;
}

const ZONE_LABELS: Record<ZoneKind, string> = {
  busy: "занято",
  lesson: "занятие",
  past: "время уже прошло",
  working_hours: "вне рабочих часов",
  days_off: "выходной",
  buffer: "буфер после занятости",
  travel: "дорога на очное занятие",
  online_only: "день только для онлайн-занятий",
  daily_limit: "уже набран лимит занятий на день",
  min_break: "нужен перерыв между занятиями",
};

/**
 * "У ученика: пара «Матанализ»" — one reason in words. `partnerName` is set when the
 * picture combines your calendar with a student's.
 */
export function reasonText(
  reason: ReasonOut,
  partnerName: string | null,
): string {
  let text = ZONE_LABELS[reason.kind];
  if (reason.kind === "busy" && reason.title)
    text = `занято: «${reason.title}»`;
  if (reason.kind === "days_off" && reason.title) {
    text = `выходной: ${reason.title}`;
  }
  if (reason.kind === "buffer" && reason.title) {
    text = `буфер после «${reason.title}»`;
  }
  if (reason.kind === "travel" && reason.title) {
    text = `дорога: «${reason.title}»`;
  }
  if (reason.rule_index !== null && reason.side === "own") {
    text += ` (правило ${reason.rule_index + 1})`;
  }
  if (!reason.hard) text += `, −${reason.weight}`;
  if (partnerName === null || reason.side === null) return capitalize(text);
  const who = reason.side === "own" ? "У вас" : `У ученика ${partnerName}`;
  return `${who}: ${text}`;
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function placeName(places: PlaceOut[], id: string): string {
  return places.find((place) => place.id === id)?.name ?? "Удалённое место";
}
