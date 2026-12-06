import type { SourceOut, SyncChanges, WeekParity } from "@/api/types";

import { plural } from "./format";

/** Index 0 is Monday, as in the API. */
export const WEEKDAYS = [
  "Понедельник",
  "Вторник",
  "Среда",
  "Четверг",
  "Пятница",
  "Суббота",
  "Воскресенье",
] as const;

export const WEEK_LABELS: Record<WeekParity, string> = {
  every: "каждую неделю",
  odd: "по нечётным",
  even: "по чётным",
};

export const SOURCE_KIND_LABELS: Record<SourceOut["kind"], string> = {
  template: "Шаблон пар",
  ics_url: "Календарь по ссылке",
  ics_file: "Импорт из файла",
  manual: "Разовые дела",
};

/** Why the last sync of a source failed (the code is stored on the source). */
const SYNC_ERRORS: Record<string, string> = {
  invalid_url: "Ссылка должна начинаться с http://, https:// или webcal://.",
  blocked_address: "Ссылки на адреса во внутренней сети не поддерживаются.",
  unreachable: "Не удалось подключиться к серверу календаря.",
  tls_error: "Не удалось проверить HTTPS-сертификат сервера календаря.",
  timeout: "Сервер календаря не ответил вовремя.",
  http_status: "Сервер календаря ответил ошибкой.",
  too_large: "Календарь больше 5 МБ.",
  too_many_redirects: "Ссылка перенаправляет слишком много раз.",
  not_ics: "По ссылке не календарь в формате iCalendar (.ics).",
};

export function syncErrorMessage(code: string): string {
  return SYNC_ERRORS[code] ?? "Не удалось обновить календарь.";
}

/** The same messages for API errors: the API prefixes these codes with "ics_". */
export const ICS_ERROR_MESSAGES: Record<string, string> = Object.fromEntries(
  Object.entries(SYNC_ERRORS).map(([code, text]) => [`ics_${code}`, text]),
);

/** "+3, изменено 1, удалено 2" — what the last sync changed, or null if nothing. */
export function changesSummary(changes: SyncChanges): string | null {
  const parts = [];
  if (changes.added) parts.push(`добавлено ${changes.added}`);
  if (changes.updated) parts.push(`изменено ${changes.updated}`);
  if (changes.removed) parts.push(`удалено ${changes.removed}`);
  if (parts.length === 0) return "без изменений";
  return parts.join(", ");
}

/** "1 пара", "3 пары", "5 пар". */
export function pairsLabel(count: number): string {
  return `${count} ${plural(count, ["пара", "пары", "пар"])}`;
}

/** "09:00:00" → "09:00" for <input type="time">. */
export function timeInput(value: string): string {
  return value.slice(0, 5);
}

/** The template editor: a new template, or one to change; `?student=` for a student. */
export function templatePath(studentId: string | undefined, sourceId = "new") {
  const path = `/app/schedule/template/${sourceId}`;
  return studentId ? `${path}?student=${studentId}` : path;
}
