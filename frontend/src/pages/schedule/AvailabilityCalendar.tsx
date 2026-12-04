import ruLocale from "@fullcalendar/core/locales/ru";
import interactionPlugin from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo } from "react";

import type { BusyRange } from "@/api/schedule";
import type { AvailabilityOut } from "@/api/types";
import { reasonText } from "@/lib/rules";

const FREE = "#0e7c6b";
const CLOSED = "#7b8784";
const SOFT = "#ff7a59";
const PARTNER_BUSY = "#3b6fd4";

/**
 * The week as the slot engine sees it: open time in green, time closed by a rule in grey,
 * time a soft rule spoils in orange, busy blocks as events. A click asks why.
 */
export function AvailabilityCalendar({
  result,
  partnerName,
  onRange,
  onPick,
}: {
  result: AvailabilityOut | undefined;
  partnerName: string | null;
  onRange: (range: BusyRange) => void;
  onPick: (start: string) => void;
}) {
  const events = useMemo(() => {
    if (!result) return [];
    const free = result.free.map((interval, index) => ({
      id: `free-${index}`,
      start: interval.start,
      end: interval.end,
      display: "background",
      color: FREE,
      extendedProps: { tip: "Свободно" },
    }));
    const zones = result.zones.map((zone, index) => {
      const tip = reasonText(zone.reason, partnerName);
      const busy = zone.reason.kind === "busy" || zone.reason.kind === "lesson";
      if (busy) {
        return {
          id: `zone-${index}`,
          title: tip,
          start: zone.start,
          end: zone.end,
          color: zone.reason.side === "partner" ? PARTNER_BUSY : CLOSED,
          extendedProps: { tip },
        };
      }
      return {
        id: `zone-${index}`,
        start: zone.start,
        end: zone.end,
        display: "background",
        color: zone.reason.hard ? CLOSED : SOFT,
        extendedProps: { tip },
      };
    });
    const picked = result.explanation
      ? [
          {
            id: "picked",
            title: result.explanation.available ? "Можно" : "Нельзя",
            start: result.explanation.start,
            end: result.explanation.end,
            color: result.explanation.available ? FREE : "#b42318",
            extendedProps: { tip: "Проверяемое время" },
          },
        ]
      : [];
    return [...free, ...zones, ...picked];
  }, [result, partnerName]);

  return (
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
  );
}
