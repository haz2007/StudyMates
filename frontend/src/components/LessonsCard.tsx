import { useState } from "react";
import { Link } from "react-router";

import { useReturnState } from "@/features/returnTo";
import {
  useCancelLesson,
  useCancelSeries,
  useConfirmLesson,
  useLessons,
} from "@/api/lessons";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LessonChargeAction } from "@/components/LessonChargeAction";
import { LessonStudy } from "@/components/LessonStudy";
import { useCurrentUser } from "@/features/currentUser";
import { LESSON_STATUS, lessonWhen } from "@/lib/lessons";
import { plural } from "@/lib/format";
import { cn } from "@/lib/utils";

const DAY = 24 * 60 * 60 * 1000;
const AHEAD_DAYS = 90;

/**
 * Lessons from yesterday to three months ahead: yours, or one student's. Requests can be
 * confirmed or declined by the tutor; either side moves or cancels a lesson.
 */
export function LessonsCard({
  studentId,
  filter,
  emptyHint = "Занятий пока нет.",
}: {
  studentId?: string;
  filter?: "requests" | "upcoming" | "history";
  emptyHint?: string;
}) {
  const returnState = useReturnState();
  const me = useCurrentUser();
  const [now] = useState(() => Date.now());
  const range = {
    start: new Date(
      now - (filter === "history" ? AHEAD_DAYS : 1) * DAY,
    ).toISOString(),
    end: new Date(
      now + (filter === "history" ? 0 : AHEAD_DAYS) * DAY,
    ).toISOString(),
  };
  const lessons = useLessons(range, studentId);
  const futureHistory = useLessons(
    filter === "history"
      ? {
          start: new Date(now).toISOString(),
          end: new Date(now + AHEAD_DAYS * DAY).toISOString(),
        }
      : null,
    studentId,
  );
  const error = lessons.error ?? futureHistory.error;
  const confirm = useConfirmLesson();
  const cancel = useCancelLesson();
  const cancelSeries = useCancelSeries();
  const [wholeSeries, setWholeSeries] = useState(false);
  const [cancelling, setCancelling] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  const items = [
    ...new Map(
      [
        ...(lessons.data ?? []),
        ...(filter === "history" ? (futureHistory.data ?? []) : []),
      ].map((lesson) => [lesson.id, lesson]),
    ).values(),
  ].filter((lesson) => {
    const hasEnded = Date.parse(lesson.ends_at) <= now;
    if (filter === "requests")
      return lesson.status === "requested" && !hasEnded;
    if (filter === "upcoming")
      return lesson.status === "confirmed" && !hasEnded;
    if (filter === "history")
      return (
        hasEnded || ["done", "cancelled", "missed"].includes(lesson.status)
      );
    return true;
  });
  const requests = items.filter((lesson) =>
    lesson.allowed_actions.includes("lesson.confirm"),
  ).length;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Занятия</CardTitle>
        <CardDescription>
          {requests > 0
            ? `${requests} ${plural(requests, ["заявка ждёт", "заявки ждут", "заявок ждут"])} вашего подтверждения.`
            : filter === "history"
              ? "Последние три месяца."
              : "Ближайшие три месяца."}
        </CardDescription>
      </CardHeader>
      <FormError error={confirm.error ?? cancel.error ?? cancelSeries.error} />
      {lessons.isPending ||
      (filter === "history" && futureHistory.isPending) ? (
        <Loading />
      ) : error ? (
        <QueryError
          error={error}
          onRetry={() => {
            void lessons.refetch();
            if (filter === "history") void futureHistory.refetch();
          }}
        />
      ) : items.length === 0 ? (
        <EmptyState>{emptyHint}</EmptyState>
      ) : (
        <ul
          aria-label="Занятия"
          className="flex flex-col divide-y divide-ink/5"
        >
          {items.map((lesson) => {
            const status = LESSON_STATUS[lesson.status];
            const withWhom =
              lesson.tutor_id === me.id
                ? lesson.student_name
                : lesson.tutor_name;
            const canBook = lesson.allowed_actions.includes("lesson.book");
            const canConfirm =
              lesson.allowed_actions.includes("lesson.confirm");
            return (
              <li
                key={lesson.id}
                className={cn(
                  "flex flex-col gap-2 py-3 first:pt-0 last:pb-0",
                  lesson.status === "cancelled" && "opacity-60",
                )}
              >
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-bold first-letter:uppercase">
                    {lessonWhen(lesson)}
                  </span>
                  <Badge tone={status.tone}>{status.label}</Badge>
                  {lesson.series_id ? <Badge>каждую неделю</Badge> : null}
                  {lesson.conflict ? (
                    <Badge tone="danger">пересекается с расписанием</Badge>
                  ) : null}
                  {lesson.late_cancellation ? (
                    <Badge tone="danger">поздняя отмена</Badge>
                  ) : null}
                </div>
                <span className="text-sm text-ink-muted">
                  {lesson.subject} · {withWhom}
                  {lesson.cancel_reason ? ` · «${lesson.cancel_reason}»` : ""}
                </span>
                {!canBook ? null : cancelling === lesson.id ? (
                  <div className="flex flex-wrap items-end gap-2">
                    <Field label="Причина" hint="Можно не писать">
                      <Input
                        maxLength={300}
                        value={reason}
                        onChange={(event) => setReason(event.target.value)}
                      />
                    </Field>
                    {lesson.series_id && !canConfirm ? (
                      <Checkbox
                        label="И все следующие занятия этой серии"
                        checked={wholeSeries}
                        onChange={(event) =>
                          setWholeSeries(event.target.checked)
                        }
                      />
                    ) : null}
                    <Button
                      variant="destructive"
                      size="sm"
                      disabled={cancel.isPending || cancelSeries.isPending}
                      onClick={() => {
                        const done = { onSuccess: () => setCancelling(null) };
                        const why = reason.trim();
                        if (lesson.series_id && wholeSeries && !canConfirm) {
                          cancelSeries.mutate(
                            { id: lesson.series_id, reason: why },
                            done,
                          );
                        } else {
                          cancel.mutate({ id: lesson.id, reason: why }, done);
                        }
                      }}
                    >
                      {canConfirm ? "Да, отклонить" : "Да, отменить"}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setCancelling(null)}
                    >
                      Не отменять
                    </Button>
                  </div>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {canConfirm ? (
                      <Button
                        size="sm"
                        disabled={confirm.isPending}
                        onClick={() => confirm.mutate(lesson.id)}
                      >
                        Подтвердить
                      </Button>
                    ) : null}
                    <Button
                      asChild
                      size="sm"
                      variant={lesson.conflict ? "default" : "outline"}
                    >
                      <Link
                        to={`/app/lessons/book/${lesson.tutoring_id}?student=${lesson.student_id}&reschedule=${lesson.id}`}
                        state={returnState}
                      >
                        Перенести
                      </Link>
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setReason("");
                        setWholeSeries(false);
                        setCancelling(lesson.id);
                      }}
                    >
                      {canConfirm ? "Отклонить" : "Отменить"}
                    </Button>
                  </div>
                )}
                {lesson.tutor_id === me.id &&
                lesson.price_kopecks > 0 &&
                (((lesson.status === "confirmed" || lesson.status === "done") &&
                  Date.parse(lesson.ends_at) <= now) ||
                  (lesson.status === "cancelled" &&
                    lesson.late_cancellation)) ? (
                  <LessonChargeAction lesson={lesson} />
                ) : null}
                {lesson.status === "confirmed" || lesson.status === "done" ? (
                  <LessonStudy lessonId={lesson.id} />
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
