import ruLocale from "@fullcalendar/core/locales/ru";
import interactionPlugin from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useState } from "react";
import { Link } from "react-router";

import { useBookingSlots } from "@/api/lessons";
import type { BusyRange } from "@/api/schedule";
import { useChildren, useStudent } from "@/api/students";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Card, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { useCurrentUser } from "@/features/currentUser";
import { useReturnState } from "@/features/returnTo";
import { formatDay, formatTime, slotStarts } from "@/lib/lessons";

import { Button } from "@/components/ui/button";

import { startHours, useDayView } from "./calendarNow";

export function BookingCalendar({ studentId }: { studentId?: string }) {
  const me = useCurrentUser();
  const children = useChildren(
    studentId === undefined && me.roles.includes("parent"),
  );
  const [pickedStudent, setStudent] = useState("");
  const childOptions = (children.data ?? []).filter(
    (child) =>
      child.permissions.schedule &&
      child.student?.allowed_actions.includes("student.schedule"),
  );
  const id =
    studentId ??
    (pickedStudent || me.student?.id || childOptions[0]?.student_id);
  const student = useStudent(id);
  const [selectedTutoring, setTutoring] = useState("");
  const tutorings = (student.data?.tutorings ?? []).filter(
    (item) => item.tutor_id !== me.id,
  );
  const tutoring =
    tutorings.find((item) => item.id === selectedTutoring) ?? tutorings[0];

  return (
    <Card>
      <CardTitle>Когда можно записаться</CardTitle>
      {studentId === undefined && childOptions.length > 0 ? (
        <label className="grid gap-1 self-start text-sm font-semibold">
          Чьё расписание
          <Select
            value={id ?? ""}
            onChange={(event) => setStudent(event.target.value)}
          >
            {me.student ? <option value={me.student.id}>Моё</option> : null}
            {childOptions.map((child) => (
              <option key={child.student_id} value={child.student_id}>
                {child.full_name}
              </option>
            ))}
          </Select>
        </label>
      ) : null}
      {!id && children.isError ? (
        <QueryError
          error={children.error}
          onRetry={() => void children.refetch()}
        />
      ) : !id && me.roles.includes("parent") && children.isPending ? (
        <Loading />
      ) : !id ? (
        <EmptyState>Нет доступного расписания ученика.</EmptyState>
      ) : student.isPending ? (
        <Loading />
      ) : student.error ? (
        <QueryError
          error={student.error}
          onRetry={() => void student.refetch()}
        />
      ) : tutoring ? (
        <>
          <label className="grid gap-1 self-start text-sm font-semibold">
            Репетитор и предмет
            <Select
              value={tutoring.id}
              onChange={(event) => setTutoring(event.target.value)}
            >
              {tutorings.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.tutor_name} · {item.subject}
                </option>
              ))}
            </Select>
          </label>
          <SlotWeek key={tutoring.id} tutoringId={tutoring.id} studentId={id} />
        </>
      ) : (
        <EmptyState>
          Пока нет репетиторов, к которым можно записаться.
        </EmptyState>
      )}
    </Card>
  );
}

function lessonWindows(starts: Date[], durationMinutes: number) {
  const windows: { start: Date; end: Date }[] = [];
  for (const start of starts) {
    const end = new Date(start.getTime() + durationMinutes * 60 * 1000);
    const previous = windows.at(-1);
    if (previous && start <= previous.end) {
      if (end > previous.end) previous.end = end;
    } else windows.push({ start, end });
  }
  return windows;
}

function closedWindows(
  range: BusyRange,
  open: ReturnType<typeof lessonWindows>,
) {
  const windows: { start: Date; end: Date }[] = [];
  let cursor = new Date(range.start);
  for (const window of open) {
    if (cursor < window.start)
      windows.push({ start: cursor, end: window.start });
    if (window.end > cursor) cursor = window.end;
  }
  const end = new Date(range.end);
  if (cursor < end) windows.push({ start: cursor, end });
  return windows;
}

function SlotWeek({
  tutoringId,
  studentId,
}: {
  tutoringId: string;
  studentId: string;
}) {
  const returnState = useReturnState();
  const [range, setRange] = useState<BusyRange | null>(null);
  const [at, setAt] = useState<string>();
  const [initialDate] = useState(() => new Date());
  // The calendar supplies its actual week, including when moving across months.
  const [fallback] = useState(() => ({
    start: initialDate.toISOString(),
    end: new Date(initialDate.getTime() + 7 * 86400000).toISOString(),
  }));
  const slots = useBookingSlots(tutoringId, range ?? fallback);
  const data = range && !slots.isPlaceholderData ? slots.data : undefined;
  const candidateStarts = data
    ? slotStarts(data.free, data.duration_minutes)
    : [];
  const dayView = useDayView(
    startHours(candidateStarts, data?.duration_minutes ?? 0),
  );
  const starts = candidateStarts.filter((date) => {
    const start = date.getHours() * 60 + date.getMinutes();
    return start >= dayView.hours.start && start < dayView.hours.end;
  });
  const selected = starts.find((date) => date.toISOString() === at);
  const selectedEnd =
    selected && data
      ? new Date(selected.getTime() + data.duration_minutes * 60 * 1000)
      : undefined;
  const durationMinutes = data?.duration_minutes ?? 0;
  const openWindows = lessonWindows(starts, durationMinutes);
  const unavailable = data && range ? closedWindows(range, openWindows) : [];

  function startAt(date: Date) {
    const timestamp = date.getTime();
    return starts.findLast(
      (start) =>
        start.getTime() <= timestamp &&
        timestamp < start.getTime() + durationMinutes * 60 * 1000,
    );
  }

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-muted">
        <span className="inline-flex items-center gap-2">
          <span
            aria-hidden="true"
            className="size-3 rounded-sm border border-ink/20 bg-white"
          />
          Можно записаться
        </span>
        <span className="inline-flex items-center gap-2">
          <span
            aria-hidden="true"
            className="sm-booking-closed size-3 rounded-sm"
          />
          Запись недоступна
        </span>
      </div>
      <p className="text-sm text-ink-muted">
        Нажмите или потяните мышью по свободному времени. Календарь выделит
        занятие целиком.
      </p>
      {slots.error ? (
        <QueryError error={slots.error} onRetry={() => void slots.refetch()} />
      ) : !data ? (
        <Loading />
      ) : starts.length === 0 ? (
        <p className="text-sm text-ink-muted">
          На этой неделе свободных слотов нет.
        </p>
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
      <div className="min-w-0 overflow-x-auto">
        <div className="sm-booking-calendar min-w-[34rem]">
          <FullCalendar
            plugins={[timeGridPlugin, interactionPlugin]}
            locale={ruLocale}
            initialDate={initialDate}
            initialView="timeGridWeek"
            headerToolbar={{
              left: "prev,next today",
              center: "title",
              right: "",
            }}
            allDaySlot={false}
            {...dayView.options}
            height="min(65vh, 39rem)"
            displayEventTime={false}
            slotDuration="00:30:00"
            events={[
              ...unavailable.map((window) => ({
                ...window,
                display: "background" as const,
                classNames: ["sm-booking-closed"],
              })),
              ...(selected && selectedEnd
                ? [
                    {
                      start: selected,
                      end: selectedEnd,
                      title: `${formatTime(selected)}–${formatTime(selectedEnd)}`,
                      backgroundColor: "#0a5c50",
                      borderColor: "#0a5c50",
                    },
                  ]
                : []),
            ]}
            selectable
            selectMirror
            selectAllow={({ start, end }) =>
              Boolean(startAt(start)) &&
              openWindows.some(
                (window) => window.start <= start && end <= window.end,
              )
            }
            select={({ start, view }) => {
              setAt(startAt(start)?.toISOString());
              view.calendar.unselect();
            }}
            dateClick={({ date }) => setAt(startAt(date)?.toISOString())}
            datesSet={({ start, end }) => {
              const next = {
                start: start.toISOString(),
                end: end.toISOString(),
              };
              setRange((current) =>
                current?.start === next.start && current.end === next.end
                  ? current
                  : next,
              );
            }}
          />
        </div>
      </div>
      {starts.length ? (
        <div className="flex flex-wrap items-end gap-3">
          <label className="grid gap-1 text-sm font-semibold">
            Время начала
            <Select
              value={selected?.toISOString() ?? ""}
              onChange={(event) => setAt(event.target.value || undefined)}
            >
              <option value="">Выберите время</option>
              {starts.map((start) => (
                <option key={start.toISOString()} value={start.toISOString()}>
                  {formatDay(start)} · {formatTime(start)}
                </option>
              ))}
            </Select>
          </label>
          {selected && selectedEnd ? (
            <Link
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-bold text-white"
              to={`/app/lessons/book/${tutoringId}?student=${studentId}&at=${encodeURIComponent(selected.toISOString())}`}
              state={returnState}
            >
              Записаться на {formatTime(selected)}–{formatTime(selectedEnd)}
            </Link>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
