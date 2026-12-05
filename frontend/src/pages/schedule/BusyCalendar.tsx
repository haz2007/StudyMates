import ruLocale from "@fullcalendar/core/locales/ru";
import dayGridPlugin from "@fullcalendar/daygrid";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo, useState } from "react";

import { useBusy, type BusyRange, type CalendarOwner } from "@/api/schedule";
import type { PlaceOut } from "@/api/types";
import { QueryError } from "@/components/states";
import {
  classColors,
  NEUTRAL,
  subjectColors,
  tint,
} from "@/lib/calendarColors";
import { browserTimeZone } from "@/lib/format";

import { CalendarLegend } from "./CalendarLegend";

const LEGEND = [
  { label: "Очно", style: { backgroundColor: NEUTRAL } },
  {
    label: "Онлайн",
    style: {
      backgroundColor: tint(NEUTRAL),
      borderColor: NEUTRAL,
      borderStyle: "dashed",
    },
  },
];

export function BusyCalendar({
  studentId,
  subjects,
  places,
}: {
  studentId: CalendarOwner;
  subjects: string[];
  places: PlaceOut[];
}) {
  const [range, setRange] = useState<BusyRange | null>(null);
  const busy = useBusy(studentId, range);

  const events = useMemo(() => {
    const colorOf = subjectColors(subjects);
    const placeName = new Map(places.map((place) => [place.id, place.name]));
    return (busy.data ?? []).map((block) => {
      const where = [
        block.place_id ? placeName.get(block.place_id) : null,
        // A meeting link says little in a small box: "Онлайн" says what matters.
        block.online ? "Онлайн" : block.location,
      ].filter(Boolean);
      return {
        id: block.id,
        title: block.title || "Занято",
        start: block.starts_at,
        end: block.ends_at,
        ...classColors(colorOf(block.title), block.online),
        extendedProps: { where: where.join(" · ") },
      };
    });
  }, [busy.data, subjects, places]);

  return (
    <div className="flex flex-col gap-3">
      {busy.error ? (
        <QueryError error={busy.error} onRetry={() => void busy.refetch()} />
      ) : null}
      <FullCalendar
        plugins={[timeGridPlugin, dayGridPlugin]}
        locale={ruLocale}
        initialView="timeGridWeek"
        headerToolbar={{
          left: "prev,next today",
          center: "title",
          right: "timeGridWeek,dayGridMonth",
        }}
        firstDay={1}
        allDaySlot={false}
        slotMinTime="07:00:00"
        slotMaxTime="23:00:00"
        height="auto"
        nowIndicator
        // Classes at the same time stand side by side instead of piling up.
        slotEventOverlap={false}
        events={events}
        eventDidMount={({ el, event }) => {
          const where = event.extendedProps.where as string;
          el.title = where ? `${event.title} — ${where}` : event.title;
        }}
        datesSet={({ start, end }) => {
          const next = { start: start.toISOString(), end: end.toISOString() };
          setRange((current) =>
            current?.start === next.start && current.end === next.end
              ? current
              : next,
          );
        }}
      />
      <CalendarLegend
        note="У каждого предмета свой цвет, прошедшие пары бледнее."
        items={LEGEND}
      />
      <p className="text-xs text-ink-muted">
        Время показано в часовом поясе {browserTimeZone()}.
      </p>
    </div>
  );
}
