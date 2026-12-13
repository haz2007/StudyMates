import { CalendarPlus } from "lucide-react";
import { Link } from "react-router";

import { useReturnState } from "@/features/returnTo";
import type { StudentDetail } from "@/api/types";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { useCurrentUser } from "@/features/currentUser";
import { LESSON_FORMAT_LABELS, formatDuration } from "@/lib/format";
import { formatRubles } from "@/lib/money";
import { allows } from "@/lib/permissions";

export function TutoringsCard({
  student,
  isSelf,
}: {
  student: StudentDetail;
  isSelf: boolean;
}) {
  const returnState = useReturnState();
  const me = useCurrentUser();
  // Who books: the student, a parent who sees the schedule, the tutor for their own
  // subject. Another tutor of the student sees the list, not a way to book.
  const seesSchedule = allows(student.allowed_actions, "student.schedule");
  const viewerTutors = student.tutorings.some(
    (item) => item.tutor_id === me.id,
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>{isSelf ? "Мои репетиторы" : "Репетиторы"}</CardTitle>
      </CardHeader>
      {student.tutorings.length === 0 ? (
        <EmptyState>
          Пока ни одного. Репетитор присылает ссылку-приглашение — откройте её,
          и занятия появятся здесь.
        </EmptyState>
      ) : (
        <ul className="flex flex-col divide-y divide-ink/5">
          {student.tutorings.map((tutoring) => (
            <li
              key={tutoring.id}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3 first:pt-0 last:pb-0"
            >
              <span className="font-bold">{tutoring.subject}</span>
              <span className="text-sm text-ink-muted">
                {tutoring.tutor_name} ·{" "}
                {formatDuration(tutoring.duration_minutes)} ·{" "}
                {LESSON_FORMAT_LABELS[tutoring.format]}
                {tutoring.price_kopecks === null
                  ? ""
                  : ` · ${formatRubles(tutoring.price_kopecks)}`}
              </span>
              {seesSchedule &&
              (!viewerTutors || tutoring.tutor_id === me.id) ? (
                <Button asChild size="sm" className="ml-auto">
                  <Link
                    to={`/app/lessons/book/${tutoring.id}?student=${student.id}`}
                    state={returnState}
                  >
                    <CalendarPlus aria-hidden="true" />
                    {tutoring.tutor_id === me.id
                      ? "Поставить занятие"
                      : "Записаться"}
                  </Link>
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
