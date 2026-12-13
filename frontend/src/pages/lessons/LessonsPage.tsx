import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useChildren } from "@/api/students";
import { PageHeader } from "@/components/AppLayout";
import { LessonsCard } from "@/components/LessonsCard";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Select } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import { PaymentsDisclosure } from "@/pages/payments/PaymentsPage";
import { ReviewQueueCard } from "@/pages/students/ReviewQueueCard";
import { useCurrentUser } from "@/features/currentUser";

export function LessonsPage() {
  const { roles } = useCurrentUser();
  const [params] = useSearchParams();
  const showPayments = params.get("section") === "payments";
  const canBook = roles.includes("tutor") || roles.includes("student");
  const children = useChildren(roles.includes("parent"));
  const [pickedChild, setPickedChild] = useState("");
  const visibleChildren = (children.data ?? []).filter((child) =>
    child.student?.allowed_actions.includes("student.schedule"),
  );
  const studentId =
    visibleChildren.find((child) => child.student_id === pickedChild)
      ?.student_id ?? (canBook ? undefined : visibleChildren[0]?.student_id);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader title="Занятия" />
        {canBook && !studentId ? (
          <Button asChild variant="outline" className="self-start">
            <Link to="/app?add=lesson">
              {roles.includes("tutor")
                ? "Назначить занятие"
                : "Записаться на занятие"}
            </Link>
          </Button>
        ) : null}
      </div>
      {roles.includes("parent") && visibleChildren.length > 0 ? (
        <label className="grid gap-1 self-start text-sm font-semibold">
          Чьи занятия
          <Select
            value={studentId ?? ""}
            onChange={(event) => setPickedChild(event.target.value)}
          >
            {canBook ? <option value="">Мои занятия</option> : null}
            {visibleChildren.map((child) => (
              <option key={child.student_id} value={child.student_id}>
                {child.full_name}
              </option>
            ))}
          </Select>
        </label>
      ) : null}
      {canBook && !studentId ? (
        <PaymentsDisclosure
          key={String(showPayments)}
          initiallyOpen={showPayments}
        />
      ) : null}
      {!canBook && roles.includes("parent") && children.isPending ? (
        <Loading />
      ) : !canBook && roles.includes("parent") && children.error ? (
        <QueryError
          error={children.error}
          onRetry={() => void children.refetch()}
        />
      ) : !canBook && !studentId ? (
        <EmptyState>Пока нет доступных занятий.</EmptyState>
      ) : (
        <Tabs
          label="Занятия"
          tabs={[
            {
              id: "requests",
              label: "Заявки",
              content: (
                <LessonsCard
                  studentId={studentId}
                  filter="requests"
                  emptyHint="Открытых заявок пока нет."
                />
              ),
            },
            {
              id: "upcoming",
              label: "Предстоящие",
              content: (
                <LessonsCard
                  studentId={studentId}
                  filter="upcoming"
                  emptyHint="Подтверждённых занятий пока нет."
                />
              ),
            },
            {
              id: "history",
              label: "История",
              content: (
                <LessonsCard
                  studentId={studentId}
                  filter="history"
                  emptyHint="В истории пока нет занятий."
                />
              ),
            },
            ...(roles.includes("tutor") && !studentId
              ? [
                  {
                    id: "review",
                    label: "На проверке",
                    content: <ReviewQueueCard />,
                  },
                ]
              : []),
          ]}
        />
      )}
    </>
  );
}
