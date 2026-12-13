import ruLocale from "@fullcalendar/core/locales/ru";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useNavigate, useSearchParams } from "react-router";
import { useMemo, useState } from "react";

import {
  useBusy,
  useStudentsBusy,
  type BusyRange,
  type CalendarOwner,
} from "@/api/schedule";
import type { CalendarOut, PlaceOut } from "@/api/types";
import { useLessons } from "@/api/lessons";
import { QueryError } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  LESSON,
  NEUTRAL,
  WRONG,
  classColors,
  lighten,
  subjectColors,
} from "@/lib/calendarColors";
import { useCurrentUser } from "@/features/currentUser";
import { lessonPanelSearch } from "@/lib/lessonPanel";
import { browserTimeZone } from "@/lib/format";

import { useDayView, workingHours } from "./calendarNow";
import { CalendarLegend } from "./CalendarLegend";

// Students' busy time: grey with stripes, so it never reads as one of your classes.
const STRIPES =
  "repeating-linear-gradient(135deg, rgb(255 255 255 / 0.35) 0 3px, transparent 3px 7px)";
const STUDENTS_LEGEND = {
  label: "Занятость учеников",
  style: { backgroundColor: NEUTRAL, backgroundImage: STRIPES },
};

const LESSON_LEGEND = { label: "Занятие", style: { backgroundColor: LESSON } };

const LEGEND = [
  { label: "Очно", style: { backgroundColor: NEUTRAL } },
  {
    label: "Онлайн",
    style: {
      backgroundColor: lighten(NEUTRAL, 0.88),
      borderColor: NEUTRAL,
      borderStyle: "dashed",
    },
  },
];

export function BusyCalendar({
  studentId,
  subjects,
  places,
  onSelect,
  students = [],
  rules = [],
}: {
  studentId: CalendarOwner;
  rules?: CalendarOut["rules"];
  subjects: string[];
  places: PlaceOut[];
  /** Time picked with the mouse; without it the calendar only shows. */
  onSelect?: (start: Date, end: Date) => void;
  /** A tutor's students: their busy time is drawn over your own, each can be hidden. */
  students?: { id: string; name: string }[];
}) {
  const [range, setRange] = useState<BusyRange | null>(null);
  const busy = useBusy(studentId, range);
  const me = useCurrentUser();
  const lessons = useLessons(range, studentId);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(() => new Set());
  const shown = students.filter((student) => !hidden.has(student.id));
  const others = useStudentsBusy(
    shown.map((student) => student.id),
    range,
  );
  const dayView = useDayView(workingHours(rules));
  const [search] = useSearchParams();
  const navigate = useNavigate();
  // When the page opened: classes that ended before it are drawn pale.
  const [now] = useState(() => Date.now());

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
        ...classColors(
          colorOf(block.title),
          block.online,
          Date.parse(block.ends_at) <= now,
        ),
        extendedProps: { where: where.join(" · ") },
      };
    });
  }, [busy.data, subjects, places, now]);

  const studentEvents = shown.flatMap((student, index) =>
    (others[index]?.data ?? []).map((block) => {
      const colors = classColors(
        NEUTRAL,
        block.online,
        Date.parse(block.ends_at) <= now,
      );
      return {
        id: `${student.id}:${block.id}`,
        title: `${student.name}: ${block.title || "Занято"}`,
        start: block.starts_at,
        end: block.ends_at,
        ...colors,
        classNames: [...(colors.classNames ?? []), "sm-hatch"],
        extendedProps: { where: "" },
      };
    }),
  );

  // Booked lessons: dark, a request waiting for the tutor striped.
  const lessonEvents = (lessons.data ?? [])
    .filter(
      (lesson) =>
        lesson.status === "requested" || lesson.status === "confirmed",
    )
    .map((lesson) => {
      const colors = classColors(
        LESSON,
        false,
        Date.parse(lesson.ends_at) <= now,
      );
      const withWhom =
        lesson.tutor_id === me.id ? lesson.student_name : lesson.tutor_name;
      return {
        id: `lesson:${lesson.id}`,
        url: lessonPanelSearch(search, lesson.id),
        title: `Занятие: ${lesson.subject} · ${withWhom}`,
        start: lesson.starts_at,
        end: lesson.ends_at,
        ...colors,
        // A lesson that busy time now overlaps: a red frame, move it.
        ...(lesson.conflict ? { borderColor: WRONG } : {}),
        classNames: lesson.status === "requested" ? ["sm-hatch"] : [],
        extendedProps: {
          where: [
            lesson.status === "requested" ? "ждёт подтверждения" : "",
            lesson.conflict ? "пересекается с расписанием" : "",
          ]
            .filter(Boolean)
            .join(", "),
        },
      };
    });

  function toggle(id: string) {
    setHidden((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="flex flex-col gap-3">
      {busy.error ? (
        <QueryError error={busy.error} onRetry={() => void busy.refetch()} />
      ) : null}
      {students.length > 0 ? (
        <div
          role="group"
          aria-label="Чья занятость на календаре"
          className="flex flex-wrap items-center gap-2"
        >
          <span className="text-sm font-semibold text-ink-muted">
            Ученики на календаре:
          </span>
          {students.map((student) => {
            const on = !hidden.has(student.id);
            return (
              <Button
                key={student.id}
                size="sm"
                variant={on ? "default" : "outline"}
                aria-pressed={on}
                onClick={() => toggle(student.id)}
              >
                {student.name}
              </Button>
            );
          })}
        </div>
      ) : null}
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
        plugins={[timeGridPlugin, dayGridPlugin, interactionPlugin]}
        locale={ruLocale}
        initialView="timeGridWeek"
        headerToolbar={{
          left: "prev,next today",
          center: "title",
          right: "timeGridWeek,dayGridMonth",
        }}
        firstDay={1}
        allDaySlot={false}
        {...dayView.options}
        selectable={Boolean(onSelect)}
        selectMirror
        select={(info) => {
          onSelect?.(info.start, info.end);
          info.view.calendar.unselect();
        }}
        // Classes at the same time stand side by side instead of piling up.
        slotEventOverlap={false}
        events={[...events, ...studentEvents, ...lessonEvents]}
        eventClick={({ event, jsEvent }) => {
          if (!event.url) return;
          jsEvent.preventDefault();
          void navigate(event.url);
        }}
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
        items={[
          ...LEGEND,
          LESSON_LEGEND,
          ...(students.length > 0 ? [STUDENTS_LEGEND] : []),
        ]}
      />
      <p className="text-xs text-ink-muted">
        Время показано в часовом поясе {browserTimeZone()}.
      </p>
    </div>
  );
}
