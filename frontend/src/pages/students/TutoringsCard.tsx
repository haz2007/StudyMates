import type { StudentDetail } from "@/api/types";
import { EmptyState } from "@/components/states";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { LESSON_FORMAT_LABELS, formatDuration } from "@/lib/format";
import { formatRubles } from "@/lib/money";

export function TutoringsCard({
  student,
  isSelf,
}: {
  student: StudentDetail;
  isSelf: boolean;
}) {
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
              className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-3 first:pt-0 last:pb-0"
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
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
