import ruLocale from "@fullcalendar/core/locales/ru";
import interactionPlugin from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo } from "react";

import type { BusyRange } from "@/api/schedule";
import type { AvailabilityOut } from "@/api/types";
import {
  CLOSED,
  FREE,
  NEUTRAL,
  PAST,
  SOFT,
  subjectColors,
  WRONG,
} from "@/lib/calendarColors";
import { reasonText } from "@/lib/rules";
import { shadeWeek, type Shade } from "@/lib/shades";

import { CalendarLegend, type LegendItem } from "./CalendarLegend";

const SHADES: Record<Shade, { color: string; classNames?: string[] }> = {
  free: { color: FREE },
  closed: { color: CLOSED, classNames: ["sm-hatch"] },
  soft: { color: SOFT },
  past: { color: PAST },
};

/** Background washes at the strength FullCalendar paints them (30%). */
const wash = (color: string) => ({ backgroundColor: `${color}4d` });

const LEGEND: LegendItem[] = [
  { label: "Можно заниматься", style: wash(FREE) },
  {
    label: "Закрыто правилом",
    className: "sm-hatch",
    style: { backgroundColor: `${CLOSED}80` },
  },
  { label: "Нарушает пожелание", style: wash(SOFT) },
  { label: "Уже прошло", style: wash(PAST) },
];

/**
 * The week as the slot engine sees it: open time in green, time closed by a rule striped
 * grey, time a soft rule spoils in orange, past time pale; your classes in their subject
 * colours, a student's in slate. A click asks why.
 */
export function AvailabilityCalendar({
  result,
  subjects,
  partnerName,
  onRange,
  onPick,
}: {
  result: AvailabilityOut | undefined;
  subjects: string[];
  partnerName: string | null;
  onRange: (range: BusyRange) => void;
  onPick: (start: string) => void;
}) {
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
          color: partner ? NEUTRAL : colorOf(reason.title),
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
            color: result.explanation.available ? FREE : WRONG,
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
  }, [result, subjects, partnerName]);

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
      <FullCalendar
        plugins={[timeGridPlugin, interactionPlugin]}
        locale={ruLocale}
        initialView="timeGridWeek"
        headerToolbar={{ left: "prev,next today", center: "title", right: "" }}
        firstDay={1}
        allDaySlot={false}
        slotMinTime="06:00:00"
        slotMaxTime="24:00:00"
        height="auto"
        nowIndicator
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
