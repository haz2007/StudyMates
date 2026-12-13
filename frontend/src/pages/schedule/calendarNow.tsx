import type { CalendarOptions } from "@fullcalendar/core";
import { useState } from "react";

import type { CalendarOut } from "@/api/types";

const pad = (value: number) => String(value).padStart(2, "0");
const clock = (minutes: number) =>
  `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}:00`;
const minutesOf = (value: string) => {
  const [hours = 0, minutes = 0] = value.split(":").map(Number);
  return hours * 60 + minutes;
};
type Hours = { start: number; end: number };
const DAY: Hours = { start: 0, end: 1440 };
const DEFAULT_HOURS: Hours = { start: 8 * 60, end: 22 * 60 };

export function workingHours(rules: CalendarOut["rules"] = []): Hours {
  const windows = rules.flatMap((rule) =>
    rule.kind === "working_hours" && rule.hard !== false ? rule.windows : [],
  );
  if (!windows.length) return DEFAULT_HOURS;
  return {
    start: Math.min(...windows.map((window) => minutesOf(window.start))),
    end: Math.max(...windows.map((window) => minutesOf(window.end) || DAY.end)),
  };
}

export function startHours(starts: Date[], duration: number): Hours {
  if (!starts.length) return DEFAULT_HOURS;
  const minutes = starts.map(
    (date) => date.getHours() * 60 + date.getMinutes(),
  );
  const start = Math.min(...minutes);
  const end = Math.min(DAY.end, Math.max(...minutes) + duration);
  return end - start >= 22 * 60 ? DEFAULT_HOURS : { start, end };
}

export function useDayView(hours: Hours = DEFAULT_HOURS) {
  const [fullDay, setFullDay] = useState(false);
  const [hour] = useState(() => new Date().getHours());
  const { start, end } = fullDay ? DAY : hours;
  const options: Partial<CalendarOptions> = {
    slotMinTime: clock(start),
    slotMaxTime: clock(end),
    height: "min(72vh, 46rem)",
    expandRows: true,
    slotLabelFormat: { hour: "2-digit", minute: "2-digit", hour12: false },
    scrollTime: clock(Math.max(start, Math.min(end - 30, (hour - 1) * 60))),
    scrollTimeReset: false,
    nowIndicator: true,
    nowIndicatorClassNames: "sm-now",
    nowIndicatorContent: ({ isAxis, date }) =>
      isAxis ? `${pad(date.getHours())}:${pad(date.getMinutes())}` : null,
  };
  return {
    options,
    hours: { start, end },
    fullDay,
    toggleHours: () => setFullDay((value) => !value),
  };
}
