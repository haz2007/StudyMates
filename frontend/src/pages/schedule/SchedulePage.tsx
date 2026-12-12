import { ArrowLeft } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useParams } from "react-router";

import { ApiError } from "@/api/errors";
import { useCalendar } from "@/api/schedule";
import { useStudent, useTutorStudents } from "@/api/students";
import { PageHeader } from "@/components/AppLayout";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Card, CardContent } from "@/components/ui/card";
import { TabCount, Tabs } from "@/components/ui/tabs";
import { useCurrentUser } from "@/features/currentUser";
import { allows } from "@/lib/permissions";

import { AddIcsCard } from "./AddIcsCard";
import { PlacesCard } from "./PlacesCard";
import { ManualBlocksCard } from "./ManualBlocksCard";
import { ScheduleTabLink } from "./ScheduleTabLink";
import { SourcesCard } from "./SourcesCard";

// FullCalendar is large: it loads only when a calendar is opened.
const BusyCalendar = lazy(() =>
  import("./BusyCalendar").then((module) => ({
    default: module.BusyCalendar,
  })),
);

/**
 * /app/schedule — your own busy time; /app/students/:studentId/schedule — a student's,
 * seen by their tutor or parent. What can be changed follows `allowed_actions`.
 */
export function SchedulePage() {
  const { studentId } = useParams();
  const calendar = useCalendar(studentId);
  const [picked, setPicked] = useState<{ start: Date; end: Date }>();
  const me = useCurrentUser();
  // Your own schedule shows your students too: one place to see everyone.
  const tutorings = useTutorStudents(
    me.roles.includes("tutor") && studentId === undefined,
  );
  const students = [
    ...new Map(
      (tutorings.data ?? []).map((item) => [
        item.student.id,
        { id: item.student.id, name: item.student.full_name },
      ]),
    ).values(),
  ];
  const student = useStudent(studentId);

  const back = studentId ? (
    <Link
      to={`/app/students/${studentId}`}
      className="inline-flex items-center gap-1 self-start text-sm font-semibold text-ink-muted hover:text-ink"
    >
      <ArrowLeft aria-hidden="true" className="size-4" />К ученику
    </Link>
  ) : null;

  if (calendar.isPending) return <Loading />;
  if (calendar.error) {
    return (
      <>
        {back}
        {calendar.error instanceof ApiError && calendar.error.status === 404 ? (
          <EmptyState>
            Расписание не найдено или у вас нет к нему доступа.
          </EmptyState>
        ) : (
          <QueryError
            error={calendar.error}
            onRetry={() => void calendar.refetch()}
          />
        )}
      </>
    );
  }

  const { sources, places, subjects, allowed_actions } = calendar.data;
  const canManage = allows(allowed_actions, "calendar.manage");
  // Blocks typed in by hand have their own card; the sources tab lists imports.
  const imported = sources.filter((source) => source.kind !== "manual");
  const manualSource = sources.find((source) => source.kind === "manual");
  const rulesHref = studentId
    ? `/app/schedule/rules?student=${studentId}`
    : "/app/schedule/rules";
  const title = student.data
    ? `Расписание: ${student.data.full_name}`
    : studentId
      ? "Расписание ученика"
      : "Моё расписание";

  return (
    <>
      {back}
      <PageHeader
        title={title}
        description="Пары и другие дела, когда заниматься нельзя. По ним подбирается время занятий."
      />
      <Tabs
        label="Расписание"
        afterTabs={
          <>
            <ScheduleTabLink to={rulesHref}>Свободное время</ScheduleTabLink>
            <ScheduleTabLink
              to={`${rulesHref}${studentId ? "&" : "?"}tab=rules`}
            >
              Правила
            </ScheduleTabLink>
          </>
        }
        tabs={[
          {
            id: "calendar",
            label: "Календарь",
            content: (
              <>
                <Card>
                  <CardContent>
                    <Suspense
                      fallback={<Loading label="Загружаем календарь…" />}
                    >
                      <BusyCalendar
                        studentId={studentId}
                        subjects={subjects}
                        places={places}
                        students={studentId ? undefined : students}
                        onSelect={
                          canManage
                            ? (start, end) => setPicked({ start, end })
                            : undefined
                        }
                      />
                    </Suspense>
                  </CardContent>
                </Card>
                {canManage ? (
                  <ManualBlocksCard
                    key={picked?.start.getTime() ?? "new"}
                    picked={picked}
                    studentId={studentId}
                    sourceId={manualSource?.id}
                  />
                ) : null}
              </>
            ),
          },
          {
            id: "sources",
            label: "Источники",
            badge: <TabCount value={imported.length} />,
            content: (
              <>
                <SourcesCard
                  sources={imported}
                  studentId={studentId}
                  canManage={canManage}
                />
                {canManage ? <AddIcsCard studentId={studentId} /> : null}
              </>
            ),
          },
          ...(canManage || places.length > 0
            ? [
                {
                  id: "places",
                  label: "Места",
                  badge: <TabCount value={places.length} />,
                  content: (
                    <PlacesCard
                      places={places}
                      studentId={studentId}
                      canManage={canManage}
                    />
                  ),
                },
              ]
            : []),
        ]}
      />
    </>
  );
}
