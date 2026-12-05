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

import { CalendarLegend, type LegendItem } from "./CalendarLegend";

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
    const free = result.free.map((interval, index) => ({
      id: `free-${index}`,
      start: interval.start,
      end: interval.end,
      display: "background",
      color: FREE,
      extendedProps: { tip: "Свободно" },
    }));
    const zones = result.zones.map((zone, index) => {
      const { reason } = zone;
      const tip = reasonText(reason, partnerName);
      const base = {
        id: `zone-${index}`,
        start: zone.start,
        end: zone.end,
        extendedProps: { tip },
      };
      if (reason.kind === "busy" || reason.kind === "lesson") {
        const partner = reason.side === "partner";
        const name = reason.title || "Занято";
        return {
          ...base,
          title: partner ? `${partnerName}: ${name}` : name,
          color: partner ? NEUTRAL : colorOf(reason.title),
        };
      }
      if (reason.kind === "past")
        return { ...base, display: "background", color: PAST };
      return reason.hard
        ? {
            ...base,
            display: "background",
            color: CLOSED,
            classNames: ["sm-hatch"],
          }
        : { ...base, display: "background", color: SOFT };
    });
    const picked = result.explanation
      ? [
          {
            id: "picked",
            title: result.explanation.available ? "Можно" : "Нельзя",
            start: result.explanation.start,
            end: result.explanation.end,
            color: result.explanation.available ? FREE : WRONG,
            classNames: ["sm-picked"],
            extendedProps: { tip: "Проверяемое время" },
          },
        ]
      : [];
    return [...free, ...zones, ...picked];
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
