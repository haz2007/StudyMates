import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router";

import { ApiError } from "@/api/errors";
import { useStudent } from "@/api/students";
import type { Me, StudentDetail } from "@/api/types";
import { PageHeader } from "@/components/AppLayout";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { useCurrentUser } from "@/features/currentUser";
import { formatDate } from "@/lib/format";

import { StudentOverview } from "./StudentOverview";

/** /app/students/:studentId — a student seen by their tutor or parent. */
export function StudentDetailPage() {
  const { studentId } = useParams();
  const me = useCurrentUser();
  const { data, isPending, error, refetch } = useStudent(studentId);

  const target = backTo(me, data);
  const back = (
    <Link
      to={target.to}
      className="inline-flex items-center gap-1 self-start text-sm font-semibold text-ink-muted hover:text-ink"
    >
      <ArrowLeft aria-hidden="true" className="size-4" />
      {target.label}
    </Link>
  );

  if (isPending) return <Loading />;
  if (error) {
    return (
      <>
        {back}
        {error instanceof ApiError && error.status === 404 ? (
          <EmptyState>
            Ученик не найден или у вас нет к нему доступа.
          </EmptyState>
        ) : (
          <QueryError error={error} onRetry={() => void refetch()} />
        )}
      </>
    );
  }

  return (
    <>
      {back}
      <div className="flex flex-col gap-2">
        <PageHeader title={data.full_name} />
        <div className="flex flex-wrap gap-2">
          {data.birth_date ? (
            <Badge>род. {formatDate(data.birth_date)}</Badge>
          ) : null}
          {data.has_account ? null : (
            <Badge>без аккаунта — профилем управляют родители</Badge>
          )}
        </div>
      </div>
      <StudentOverview student={data} isSelf={me.student?.id === data.id} />
    </>
  );
}

/** Back to the list this student was opened from: the user's own, a parent's, a tutor's. */
function backTo(me: Me, student: StudentDetail | undefined) {
  if (student) {
    if (me.student?.id === student.id) {
      return { to: "/app/student", label: "В кабинет ученика" };
    }
    if (student.guardians.some((guardian) => guardian.guardian_id === me.id)) {
      return { to: "/app/parent", label: "К детям" };
    }
    if (student.tutorings.some((tutoring) => tutoring.tutor_id === me.id)) {
      return { to: "/app/tutor", label: "К ученикам" };
    }
  }
  return { to: "/app", label: "На главную" };
}
