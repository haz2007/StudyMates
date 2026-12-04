const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
});

const dateTimeFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  hour: "2-digit",
  minute: "2-digit",
});

/** "2008-04-01" (a calendar date, no time zone) → "1 апреля 2008 г." */
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return dateFormat.format(new Date(year ?? 0, (month ?? 1) - 1, day ?? 1));
}

/** An ISO timestamp → "3 декабря, 14:05" in the browser's time zone. */
export function formatDateTime(isoDateTime: string): string {
  return dateTimeFormat.format(new Date(isoDateTime));
}

/** Russian plural forms: plural(5, ["минута", "минуты", "минут"]) → "минут". */
export function plural(n: number, forms: [string, string, string]): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return forms[0];
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return forms[1];
  return forms[2];
}

export function formatDuration(minutes: number): string {
  return `${minutes} ${plural(minutes, ["минута", "минуты", "минут"])}`;
}

export const LESSON_FORMAT_LABELS = {
  online: "Онлайн",
  offline: "Очно",
} as const;

export const ROLE_LABELS = {
  tutor: "Репетитор",
  student: "Ученик",
  parent: "Родитель",
} as const;

/** The browser's IANA time zone, e.g. "Europe/Moscow". */
export function browserTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Moscow";
}

/** Today as "YYYY-MM-DD" in local time, for `max` of date inputs. */
export function todayIso(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

const slotDay = new Intl.DateTimeFormat("ru-RU", {
  weekday: "short",
  day: "numeric",
  month: "short",
});

const clock = new Intl.DateTimeFormat("ru-RU", {
  hour: "2-digit",
  minute: "2-digit",
});

/** Two ISO timestamps → "пн, 7 дек., 11:00–12:00" in the browser's time zone. */
export function formatSlot(start: string, end: string): string {
  const from = new Date(start);
  return `${slotDay.format(from)}, ${clock.format(from)}–${clock.format(new Date(end))}`;
}
