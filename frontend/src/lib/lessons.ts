import type { LessonOut } from "@/api/types";

type Tone = "neutral" | "success" | "warning" | "danger";

export const LESSON_STATUS: Record<
  LessonOut["status"],
  { label: string; tone: Tone }
> = {
  requested: { label: "ждёт подтверждения", tone: "warning" },
  confirmed: { label: "подтверждено", tone: "success" },
  done: { label: "прошло", tone: "neutral" },
  cancelled: { label: "отменено", tone: "danger" },
  missed: { label: "пропущено", tone: "danger" },
};

const MINUTE = 60 * 1000;

/**
 * Every start on the grid where a lesson of this length fits into the free time, from
 * now on. Free stretches come from the server already long enough for the lesson.
 */
export function slotStarts(
  free: readonly { start: string; end: string }[],
  durationMinutes: number,
  stepMinutes = 30,
  now = Date.now(),
): Date[] {
  const step = stepMinutes * MINUTE;
  const duration = durationMinutes * MINUTE;
  const starts: Date[] = [];
  for (const interval of free) {
    const end = Date.parse(interval.end);
    for (
      let time = Math.ceil(Date.parse(interval.start) / step) * step;
      time + duration <= end;
      time += step
    ) {
      if (time > now) starts.push(new Date(time));
    }
  }
  return starts;
}

const dayFormat = new Intl.DateTimeFormat("ru-RU", {
  weekday: "short",
  day: "numeric",
  month: "long",
});
const timeFormat = new Intl.DateTimeFormat("ru-RU", {
  hour: "2-digit",
  minute: "2-digit",
});

/** "пн, 7 декабря" */
export function formatDay(date: Date): string {
  return dayFormat.format(date);
}

/** "17:00" */
export function formatTime(date: Date): string {
  return timeFormat.format(date);
}

/** "пн, 7 декабря, 17:00–18:00" */
export function lessonWhen(lesson: { starts_at: string; ends_at: string }) {
  const start = new Date(lesson.starts_at);
  return `${formatDay(start)}, ${formatTime(start)}–${formatTime(new Date(lesson.ends_at))}`;
}

/** Starts grouped by local day, in order. */
export function byDay(starts: readonly Date[]): [string, Date[]][] {
  const days = new Map<string, Date[]>();
  for (const start of starts) {
    const key = start.toDateString();
    days.set(key, [...(days.get(key) ?? []), start]);
  }
  return [...days.entries()];
}
