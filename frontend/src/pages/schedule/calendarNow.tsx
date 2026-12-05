import type { CalendarOptions } from "@fullcalendar/core";
import { useState } from "react";

const pad = (value: number) => String(value).padStart(2, "0");

/**
 * Week view options shared by the calendars: the whole day in a window of its own,
 * opened at the current hour, with a line for "now" that moves down as the day goes and
 * the time on it.
 */
export function useDayView(): Partial<CalendarOptions> {
  // An hour of what came before stays in view above the line.
  const [scrollTime] = useState(() => {
    const now = new Date();
    return `${pad(Math.max(now.getHours() - 1, 0))}:00:00`;
  });
  return {
    slotMinTime: "00:00:00",
    slotMaxTime: "24:00:00",
    height: "min(72vh, 46rem)",
    expandRows: true,
    // "09:00" rather than "9": the axis is wide enough for the time on the line.
    slotLabelFormat: { hour: "2-digit", minute: "2-digit", hour12: false },
    scrollTime,
    scrollTimeReset: false,
    nowIndicator: true,
    nowIndicatorClassNames: "sm-now",
    nowIndicatorContent: ({ isAxis, date }) =>
      isAxis ? `${pad(date.getHours())}:${pad(date.getMinutes())}` : null,
  };
}
