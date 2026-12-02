import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router";

import { ApiError } from "@/api/errors";
import { useStudent } from "@/api/students";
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

  const back = (
    <Link
      to="/app"
      className="inline-flex items-center gap-1 self-start text-sm font-semibold text-ink-muted hover:text-ink"
    >
      <ArrowLeft aria-hidden="true" className="size-4" />В кабинет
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
