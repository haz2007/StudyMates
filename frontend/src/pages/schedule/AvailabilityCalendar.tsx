import ruLocale from "@fullcalendar/core/locales/ru";
import interactionPlugin from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo, useState } from "react";

import type { BusyRange } from "@/api/schedule";
import { Button } from "@/components/ui/button";
import type { AvailabilityOut, CalendarOut } from "@/api/types";
import {
  classColors,
  FREE,
  lighten,
  NEUTRAL,
  SHADE_COLORS,
  subjectColors,
  WRONG,
} from "@/lib/calendarColors";
import { reasonText } from "@/lib/rules";
import { shadeWeek, type Shade } from "@/lib/shades";

import { useDayView, workingHours } from "./calendarNow";
import { CalendarLegend, type LegendItem } from "./CalendarLegend";

const SHADES: Record<Shade, { color: string; classNames?: string[] }> = {
  free: { color: SHADE_COLORS.free },
  closed: { color: SHADE_COLORS.closed, classNames: ["sm-hatch"] },
  soft: { color: SHADE_COLORS.soft },
  past: { color: SHADE_COLORS.past },
};

const LEGEND: LegendItem[] = [
  { label: "Можно заниматься", style: { backgroundColor: SHADE_COLORS.free } },
  {
    label: "Закрыто правилом",
    className: "sm-hatch",
    style: { backgroundColor: SHADE_COLORS.closed },
  },
  {
    label: "Нарушает пожелание",
    style: { backgroundColor: SHADE_COLORS.soft },
  },
  { label: "Уже прошло", style: { backgroundColor: SHADE_COLORS.past } },
];

/**
 * The week as the slot engine sees it, one layer over another by importance: classes
 * (yours in their subject colours, a student's in slate), then past time, time closed by
 * a rule (striped), time a soft rule spoils (orange) and free time (green). Every fill
 * is solid, so layers never mix. A click asks why.
 */
export function AvailabilityCalendar({
  result,
  subjects,
  rules,
  partnerName,
  onRange,
  onPick,
}: {
  result: AvailabilityOut | undefined;
  subjects: string[];
  rules: CalendarOut["rules"];
  partnerName: string | null;
  onRange: (range: BusyRange) => void;
  onPick: (start: string) => void;
}) {
  const dayView = useDayView(workingHours(rules));
  // When the page opened: classes that ended before it are drawn pale.
  const [now] = useState(() => Date.now());
  const events = useMemo(() => {
    if (!result) return [];
    const colorOf = subjectColors(subjects);
    // One shade per stretch of time: zones that cover each other do not pile up.
    const shades = shadeWeek(result).map((segment, index) => ({
      id: `shade-${index}`,
      start: segment.start,
      end: segment.end,
      display: "background",
      ...SHADES[segment.shade],
      extendedProps: {
        tip:
          segment.shade === "free"
            ? "Свободно"
            : segment.reasons
                .map((reason) => reasonText(reason, partnerName))
                .join("\n"),
      },
    }));
    const blocks = result.zones
      .filter(
        ({ reason }) => reason.kind === "busy" || reason.kind === "lesson",
      )
      .map((zone, index) => {
        const { reason } = zone;
        const partner = reason.side === "partner";
        const name = reason.title || "Занято";
        return {
          id: `block-${index}`,
          title: partner ? `${partnerName}: ${name}` : name,
          start: zone.start,
          end: zone.end,
          ...classColors(
            partner ? NEUTRAL : colorOf(reason.title),
            false,
            Date.parse(zone.end) <= now,
          ),
          extendedProps: { tip: reasonText(reason, partnerName) },
        };
      });
    // The time being checked is outlined across the whole day column, not squeezed
    // in next to a class.
    const picked = result.explanation
      ? [
          {
            id: "picked",
            start: result.explanation.start,
            end: result.explanation.end,
            display: "background",
            color: lighten(result.explanation.available ? FREE : WRONG, 0.45),
            classNames: ["sm-picked"],
            extendedProps: {
              tip: result.explanation.available
                ? "Проверяемое время: можно"
                : "Проверяемое время: нельзя",
            },
          },
        ]
      : [];
    return [...shades, ...blocks, ...picked];
  }, [result, subjects, partnerName, now]);

  const legend = partnerName
    ? [
        ...LEGEND,
        {
          label: `Пары ученика ${partnerName}`,
          style: { backgroundColor: NEUTRAL },
        },
      ]
    : LEGEND;

  return (
    <div className="flex flex-col gap-3">
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="self-end"
        onClick={dayView.toggleHours}
      >
        {dayView.fullDay ? "Сократить день" : "Показать весь день"}
      </Button>
      <FullCalendar
        plugins={[timeGridPlugin, interactionPlugin]}
        locale={ruLocale}
        initialView="timeGridWeek"
        headerToolbar={{ left: "prev,next today", center: "title", right: "" }}
        firstDay={1}
        allDaySlot={false}
        {...dayView.options}
        slotEventOverlap={false}
        events={events}
        eventDidMount={({ el, event }) => {
          el.title = event.extendedProps.tip as string;
        }}
        dateClick={({ date }) => onPick(date.toISOString())}
        datesSet={({ start, end }) =>
          onRange({ start: start.toISOString(), end: end.toISOString() })
        }
      />
      <CalendarLegend items={legend} />
    </div>
  );
}
