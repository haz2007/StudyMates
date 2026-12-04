import ruLocale from "@fullcalendar/core/locales/ru";
import dayGridPlugin from "@fullcalendar/daygrid";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useMemo, useState } from "react";

import { useBusy, type BusyRange, type CalendarOwner } from "@/api/schedule";
import type { PlaceOut, SourceOut } from "@/api/types";
import { QueryError } from "@/components/states";
import { browserTimeZone } from "@/lib/format";

// One colour per source, in the order the sources were added.
const SOURCE_COLORS = ["#0e7c6b", "#ff7a59", "#3b6fd4", "#9b51b5", "#c28a00"];

export function BusyCalendar({
  studentId,
  sources,
  places,
}: {
  studentId: CalendarOwner;
  sources: SourceOut[];
  places: PlaceOut[];
}) {
  const [range, setRange] = useState<BusyRange | null>(null);
  const busy = useBusy(studentId, range);

  const events = useMemo(() => {
    const color = new Map(
      sources.map((source, index) => [
        source.id,
        SOURCE_COLORS[index % SOURCE_COLORS.length],
      ]),
    );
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
        color: color.get(block.source_id),
        extendedProps: { where: where.join(" · ") },
      };
    });
  }, [busy.data, sources, places]);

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
      <p className="text-xs text-ink-muted">
        Время показано в часовом поясе {browserTimeZone()}.
      </p>
    </div>
  );
}
