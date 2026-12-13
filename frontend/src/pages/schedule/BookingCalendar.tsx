import ruLocale from "@fullcalendar/core/locales/ru";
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
import { formatTime, slotStarts } from "@/lib/lessons";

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
  const starts = data ? slotStarts(data.free, data.duration_minutes) : [];
  const selected = starts.find((date) => date.toISOString() === at);

  return (
    <>
      <p className="text-sm text-ink-muted">
        Зелёные отметки — время, с которого можно начать занятие. В остальное
        время запись недоступна.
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
      <div className="min-w-0 overflow-x-auto">
        <div className="min-w-[34rem]">
          <FullCalendar
            plugins={[timeGridPlugin]}
            locale={ruLocale}
            initialDate={initialDate}
            initialView="timeGridWeek"
            headerToolbar={{
              left: "prev,next today",
              center: "title",
              right: "",
            }}
            allDaySlot={false}
            slotMinTime="00:00:00"
            slotMaxTime="24:00:00"
            scrollTime="09:00:00"
            height="min(65vh, 39rem)"
            displayEventTime={false}
            events={starts.map((start) => ({
              title: formatTime(start),
              start,
              end: new Date(start.getTime() + 30 * 60 * 1000),
              backgroundColor: "#e7f2f0",
              borderColor: "#6eb0a6",
              textColor: "#0a5c50",
              interactive: true,
            }))}
            eventClick={({ event }) => setAt(event.start?.toISOString())}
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
      {selected ? (
        <Link
          className="self-start rounded-lg bg-brand-600 px-4 py-2 text-sm font-bold text-white"
          to={`/app/lessons/book/${tutoringId}?student=${studentId}&at=${encodeURIComponent(selected.toISOString())}`}
          state={returnState}
        >
          Записаться на {formatTime(selected)}
        </Link>
      ) : null}
    </>
  );
}
