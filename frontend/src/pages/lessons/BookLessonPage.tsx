import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import {
  useBookLesson,
  useBookSeries,
  useBookingSlots,
  useRescheduleLesson,
} from "@/api/lessons";
import type { BusyRange } from "@/api/schedule";
import { useStudent } from "@/api/students";
import type { LessonOut } from "@/api/types";
import { PageHeader } from "@/components/AppLayout";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Select } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { BackLink } from "@/components/ui/back-link";
import { useReturnTo } from "@/features/returnTo";
import { useCurrentUser } from "@/features/currentUser";
import {
  byDay,
  formatDay,
  formatTime,
  lessonWhen,
  slotStarts,
} from "@/lib/lessons";

const MINUTE = 60 * 1000;
const WEEKS = [4, 8, 12, 16, 26];

type Done =
  | { kind: "lesson"; lesson: LessonOut }
  | { kind: "series"; booked: LessonOut[]; skipped: string[] };

/** Seven days from today, `offset` weeks on. */
function weekFrom(offset: number): BusyRange {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() + 7 * offset);
  const end = new Date(start);
  end.setDate(end.getDate() + 7);
  return { start: start.toISOString(), end: end.toISOString() };
}

/**
 * /app/lessons/book/:tutoringId?student=…[&reschedule=lessonId]: the times when both
 * sides are free, a week at a time; pick one and book it (or move a lesson there).
 */
export function BookLessonPage() {
  const { tutoringId = "" } = useParams();
  const [params] = useSearchParams();
  const studentId = params.get("student") ?? undefined;
  const rescheduleId = params.get("reschedule");
  const me = useCurrentUser();
  const student = useStudent(studentId);
  const tutoring = student.data?.tutorings.find(
    (item) => item.id === tutoringId,
  );
  const isTutor = tutoring?.tutor_id === me.id;

  const [initialSlot] = useState(() => {
    const date = params.get("at");
    const timestamp = date ? Date.parse(date) : Number.NaN;
    return timestamp > Date.now() ? new Date(timestamp) : null;
  });
  const [week, setWeek] = useState(() => {
    const day = (date: Date) =>
      Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
    const offset = initialSlot
      ? Math.max(
          0,
          Math.floor((day(initialSlot) - day(new Date())) / (7 * 86400000)),
        )
      : 0;
    return { offset, range: weekFrom(offset) };
  });
  const slots = useBookingSlots(tutoringId, week.range);
  const book = useBookLesson();
  const reschedule = useRescheduleLesson();
  const series = useBookSeries();
  const [weekly, setWeekly] = useState(false);
  const [weeks, setWeeks] = useState(8);
  const mutation = rescheduleId ? reschedule : weekly ? series : book;
  const [picked, setPicked] = useState<Date | null>(initialSlot);
  const [done, setDone] = useState<Done | null>(null);

  const fallback =
    studentId && !isTutor && me.student?.id !== studentId
      ? `/app/students/${studentId}?tab=lessons`
      : isTutor
        ? "/app/lessons"
        : me.student?.id === studentId
          ? "/app/student?tab=lessons"
          : "/app/lessons";
  const { to: listHref, contextual } = useReturnTo(fallback);
  const duration = slots.data?.duration_minutes ?? tutoring?.duration_minutes;
  const starts = slots.data
    ? slotStarts(slots.data.free, slots.data.duration_minutes)
    : [];

  const pickedIsFree =
    !slots.isPlaceholderData &&
    starts.some((start) => start.getTime() === picked?.getTime());

  function move(by: number) {
    setPicked(null);
    setWeek((current) => ({
      offset: current.offset + by,
      range: weekFrom(current.offset + by),
    }));
  }

  function submit() {
    if (!picked || !pickedIsFree) return;
    const startsAt = picked.toISOString();
    const onSuccess = (lesson: LessonOut) => {
      setDone({ kind: "lesson", lesson });
      setPicked(null);
    };
    if (!rescheduleId && weekly) {
      series.mutate(
        { tutoring_id: tutoringId, starts_at: startsAt, weeks },
        {
          onSuccess: (result) => {
            setDone({
              kind: "series",
              booked: result.booked,
              skipped: result.skipped.map((week) =>
                formatDay(new Date(week.starts_at)),
              ),
            });
            setPicked(null);
          },
        },
      );
    } else if (rescheduleId) {
      reschedule.mutate(
        { id: rescheduleId, starts_at: startsAt },
        { onSuccess },
      );
    } else {
      book.mutate(
        { tutoring_id: tutoringId, starts_at: startsAt },
        { onSuccess },
      );
    }
  }

  const lastDay = new Date(Date.parse(week.range.end) - MINUTE);

  return (
    <>
      <BackLink to={listHref} label={contextual ? "Назад" : "К занятиям"} />
      <PageHeader
        title={rescheduleId ? "Перенос занятия" : "Запись на занятие"}
        description={
          tutoring
            ? `${tutoring.subject} · ${isTutor ? student.data?.full_name : tutoring.tutor_name}`
            : undefined
        }
      />
      {done ? (
        <Alert>
          {done.kind === "lesson"
            ? done.lesson.status === "confirmed"
              ? `Занятие записано: ${lessonWhen(done.lesson)}.`
              : `Заявка отправлена репетитору: ${lessonWhen(done.lesson)}. Занятие станет подтверждённым, когда репетитор его примет.`
            : `${done.booked[0]?.status === "confirmed" ? "Записано" : "Отправлено на подтверждение"} занятий: ${done.booked.length}, каждую неделю.${done.skipped.length > 0 ? ` Пропущены недели, где время занято: ${done.skipped.join("; ")}.` : ""}`}{" "}
          <Link to={listHref} className="font-semibold underline">
            К занятиям
          </Link>
        </Alert>
      ) : null}
      <Card>
        <CardHeader>
          <CardTitle>Когда свободны оба</CardTitle>
          <CardDescription>
            {isTutor
              ? "По вашим парам и правилам и по расписанию ученика."
              : "По вашему расписанию и правилам и по занятости репетитора: у него видно только «занято», без подробностей."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-between gap-2 rounded-xl bg-surface p-2">
            <Button
              variant="outline"
              size="icon"
              aria-label="Предыдущая неделя"
              disabled={week.offset === 0}
              onClick={() => move(-1)}
            >
              <ChevronLeft aria-hidden="true" />
            </Button>
            <span className="text-center text-sm font-bold sm:text-base">
              {formatDay(new Date(week.range.start))} — {formatDay(lastDay)}
            </span>
            <Button
              variant="outline"
              size="icon"
              aria-label="Следующая неделя"
              onClick={() => move(1)}
            >
              <ChevronRight aria-hidden="true" />
            </Button>
          </div>
          <FormError error={mutation.error} />
          {slots.isPending ? (
            <Loading />
          ) : slots.error ? (
            <QueryError
              error={slots.error}
              onRetry={() => void slots.refetch()}
            />
          ) : starts.length === 0 ? (
            <EmptyState>
              На этой неделе общего свободного времени нет. Посмотрите
              следующую.
            </EmptyState>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {byDay(starts).map(([key, times]) => (
                <section
                  key={key}
                  aria-label={formatDay(times[0]!)}
                  className="flex flex-col gap-3 rounded-xl border border-ink/10 bg-surface/50 p-3"
                >
                  <h3 className="text-sm font-bold first-letter:uppercase">
                    {formatDay(times[0]!)}
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {times.map((time) => {
                      const on = picked?.getTime() === time.getTime();
                      return (
                        <Button
                          key={time.toISOString()}
                          size="sm"
                          variant={on ? "default" : "outline"}
                          aria-pressed={on}
                          onClick={() => setPicked(time)}
                          className="min-h-9 min-w-16 tabular-nums"
                        >
                          {formatTime(time)}
                        </Button>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          )}
          {picked && pickedIsFree && duration ? (
            <div className="sticky bottom-3 z-10 flex flex-wrap items-center gap-3 rounded-xl bg-brand-50 p-3 shadow-md ring-1 ring-brand-300">
              <span className="font-semibold first-letter:uppercase">
                {formatDay(picked)}, {formatTime(picked)}–
                {formatTime(new Date(picked.getTime() + duration * MINUTE))}
              </span>
              {rescheduleId ? null : (
                <div className="flex flex-wrap items-center gap-2">
                  <Checkbox
                    label="Каждую неделю"
                    checked={weekly}
                    onChange={(event) => setWeekly(event.target.checked)}
                  />
                  {weekly ? (
                    <Select
                      aria-label="Сколько недель"
                      className="w-auto"
                      value={weeks}
                      onChange={(event) => setWeeks(Number(event.target.value))}
                    >
                      {WEEKS.map((count) => (
                        <option key={count} value={count}>
                          {count} недель
                        </option>
                      ))}
                    </Select>
                  ) : null}
                </div>
              )}
              <Button
                className="ml-auto"
                disabled={mutation.isPending}
                onClick={submit}
              >
                {rescheduleId
                  ? "Перенести сюда"
                  : isTutor
                    ? "Поставить занятие"
                    : "Записаться"}
              </Button>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
