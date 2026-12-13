import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useReviewQueue } from "@/api/homework";
import { useInvitations } from "@/api/invitations";
import { useLessons } from "@/api/lessons";
import { useCalendar } from "@/api/schedule";
import { useStudent, useTutorStudents } from "@/api/students";
import type { Role } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { useReturnState } from "@/features/returnTo";
import { useCurrentUser } from "@/features/currentUser";
import { plural } from "@/lib/format";
import { lessonPanelSearch } from "@/lib/lessonPanel";
import { LESSON_STATUS, lessonWhen } from "@/lib/lessons";
import { allows } from "@/lib/permissions";
import { cn } from "@/lib/utils";

import { ParentPaymentSummary } from "./payments/ParentPaymentSummary";
import { PaymentSummary } from "./payments/PaymentSummary";
import { DashboardWeek } from "./DashboardWeek";
import { ManualBlocksCard } from "./schedule/ManualBlocksCard";

type Todo = {
  id: string;
  text: string;
  to: string;
  action: string;
  /** Something went wrong or someone waits for an answer, not just a next step. */
  urgent?: boolean;
};

export function DashboardPage() {
  const me = useCurrentUser();
  const navigate = useNavigate();
  const returnState = useReturnState();
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const [openAction, setOpenAction] = useState<"book" | "busy">();
  const action =
    openAction ?? (params.get("add") === "lesson" ? "book" : undefined);
  function setAction(next?: "book" | "busy") {
    setOpenAction(next);
    if (params.has("add")) {
      const remaining = new URLSearchParams(params);
      remaining.delete("add");
      setParams(remaining, { replace: true });
    }
  }
  const [booking, setBooking] = useState("");
  const has = (role: Role) => me.roles.includes(role);

  const calendar = useCalendar(undefined);
  const invitations = useInvitations();
  const reviewQueue = useReviewQueue(has("tutor"));
  const students = useTutorStudents(has("tutor"));
  const student = useStudent(me.student?.id);
  const [ahead] = useState(() => ({
    start: new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString(),
    now: Date.now(),
    end: new Date(Date.now() + 90 * 24 * 60 * 60 * 1000).toISOString(),
  }));
  const lessons = useLessons({ start: ahead.start, end: ahead.end });
  const activeLessons = (lessons.data ?? []).filter(
    (lesson) => lesson.status === "requested" || lesson.status === "confirmed",
  );
  const canBook = has("tutor") || has("student");
  const upcoming = activeLessons.filter(
    (lesson) => Date.parse(lesson.starts_at) >= ahead.now,
  );
  const nextLesson = upcoming
    .slice()
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at))[0];
  const requests = upcoming.filter((lesson) =>
    lesson.allowed_actions.includes("lesson.confirm"),
  ).length;

  const pending = (invitations.data ?? []).filter(
    (invitation) => invitation.status === "pending",
  );
  const sentByTutor = pending.filter(
    (invitation) => invitation.kind === "student",
  ).length;
  const sentToParents = pending.filter(
    (invitation) =>
      invitation.kind === "guardian" &&
      invitation.student_id === me.student?.id,
  ).length;
  const sources = calendar.data?.sources.filter(
    (source) => source.kind !== "manual",
  );
  const rules = calendar.data?.rules;
  const guardians = student.data?.guardians;

  const todos: Todo[] = [];
  if (me.roles.length === 0) {
    todos.push({
      id: "role",
      text: "Выберите, кто вы в StudyMates: репетитор, ученик или родитель.",
      to: "/app/profile",
      action: "Выбрать роль",
    });
  }
  const conflicts = upcoming.filter((lesson) => lesson.conflict);
  for (const lesson of conflicts.slice(0, 3)) {
    todos.push({
      id: `conflict-${lesson.id}`,
      text: `Занятие ${lessonWhen(lesson)} (${lesson.subject}) пересекается с новым расписанием: его стоит перенести.`,
      to: `/app/lessons/book/${lesson.tutoring_id}?student=${lesson.student_id}&reschedule=${lesson.id}`,
      action: "Перенести",
      urgent: true,
    });
  }
  if (requests > 0) {
    todos.push({
      id: "lesson-requests",
      text: `${requests} ${plural(requests, ["заявка на занятие ждёт", "заявки на занятия ждут", "заявок на занятия ждут"])} вашего подтверждения.`,
      to: "/app/lessons?tab=requests",
      action: "Открыть",
      urgent: true,
    });
  }
  const reviewCount = reviewQueue.data?.length ?? 0;
  if (reviewCount > 0) {
    todos.push({
      id: "homework-review",
      text: `${reviewCount} ${plural(reviewCount, ["работа ждёт", "работы ждут", "работ ждут"])} проверки.`,
      to: "/app/lessons?tab=review",
      action: "Проверить работы",
    });
  }
  for (const guardian of guardians ?? []) {
    if (
      guardian.consent_status === "pending" &&
      allows(guardian.allowed_actions, "guardian_link.consent")
    ) {
      todos.push({
        id: `consent-${guardian.link_id}`,
        text: `${guardian.guardian_name} просит доступ к вашей учёбе.`,
        to: "/app/student?tab=parents",
        action: "Решить",
        urgent: true,
      });
    }
  }
  for (const source of sources ?? []) {
    if (source.last_sync_error) {
      todos.push({
        id: `sync-${source.id}`,
        text: `Не удалось обновить расписание «${source.name}».`,
        to: "/app/schedule?tab=sources",
        action: "Проверить",
        urgent: true,
      });
    }
  }
  if ((has("tutor") || has("student")) && sources?.length === 0) {
    todos.push({
      id: "sources",
      text: "Добавьте расписание пар: тогда свободное время посчитается с учётом занятости.",
      to: "/app/schedule?tab=sources",
      action: "Добавить",
    });
  } else if (sources?.length && rules?.length === 0) {
    todos.push({
      id: "rules",
      text: "Задайте рабочие часы и время на дорогу, чтобы занятия не попадали на неудобное время.",
      to: "/app/schedule/rules?tab=rules",
      action: "Задать",
    });
  }
  if (
    has("tutor") &&
    students.data?.length === 0 &&
    invitations.data &&
    sentByTutor === 0
  ) {
    todos.push({
      id: "first-student",
      text: "Пригласите первого ученика: он получит ссылку с вашими условиями.",
      to: "/app/tutor?tab=invite",
      action: "Пригласить",
    });
  }
  for (const [count, to] of [
    [sentByTutor, "/app/tutor?tab=invitations"],
    [sentToParents, "/app/student?tab=invitations"],
  ] as const) {
    if (count > 0) {
      todos.push({
        id: to,
        text: `${count} ${plural(count, ["приглашение ждёт", "приглашения ждут", "приглашений ждут"])} ответа. Приглашение принимают по ссылке из письма; ссылку можно скопировать и отправить самому.`,
        to,
        action: "Открыть",
      });
    }
  }

  const bookingOptions = [
    ...(students.data ?? []).map((item) => ({
      href: `/app/lessons/book/${item.id}?student=${item.student.id}`,
      label: `${item.student.full_name} · ${item.subject}`,
    })),
    ...(student.data?.tutorings ?? []).map((item) => ({
      href: `/app/lessons/book/${item.id}?student=${student.data?.id}`,
      label: `${item.tutor_name} · ${item.subject}`,
    })),
  ];
  const canClose = allows(
    calendar.data?.allowed_actions ?? [],
    "calendar.manage",
  );

  return (
    <>
      <div className="overflow-hidden rounded-[1.5rem] border border-ink/10 bg-white">
        <header className="flex flex-wrap items-center justify-between gap-5 bg-brand-50 px-5 py-7 sm:px-8 sm:py-9">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-ink-muted first-letter:uppercase">
              {new Intl.DateTimeFormat("ru-RU", {
                weekday: "long",
                day: "numeric",
                month: "long",
              }).format(ahead.now)}
            </p>
            <h1 className="mt-1 text-3xl font-extrabold tracking-tight sm:text-4xl">
              Здравствуйте, {me.full_name}!
            </h1>
            {nextLesson ? (
              <Link
                className="mt-3 inline-block text-sm text-brand-600 hover:underline"
                to={lessonPanelSearch(params, nextLesson.id)}
              >
                <b>
                  {lessonWhen(nextLesson)} · {nextLesson.subject}
                </b>
                {" · "}
                {nextLesson.tutor_id === me.id
                  ? nextLesson.student_name
                  : nextLesson.tutor_name}
                {" · "}
                {LESSON_STATUS[nextLesson.status].label}
              </Link>
            ) : lessons.isSuccess ? (
              <p className="mt-3 text-sm text-ink-muted">
                Предстоящих занятий пока нет
              </p>
            ) : null}
          </div>
          {canBook || canClose ? (
            <div className="relative">
              <Button
                aria-expanded={adding}
                aria-controls="dashboard-add-actions"
                onClick={() => setAdding(!adding)}
              >
                <span aria-hidden="true">＋</span> Добавить
              </Button>
              <div
                id="dashboard-add-actions"
                hidden={!adding}
                className="absolute left-0 z-10 mt-2 min-w-52 rounded-xl border border-ink/10 bg-white p-2 shadow-lg sm:right-0 sm:left-auto"
              >
                {canBook ? (
                  <Button
                    variant="ghost"
                    className="w-full justify-start"
                    onClick={() => {
                      setAdding(false);
                      setAction("book");
                    }}
                  >
                    {has("tutor")
                      ? "Назначить занятие"
                      : "Записаться на занятие"}
                  </Button>
                ) : null}
                {canClose ? (
                  <Button
                    variant="ghost"
                    className="w-full justify-start"
                    onClick={() => {
                      setAdding(false);
                      setAction("busy");
                    }}
                  >
                    Закрыть время
                  </Button>
                ) : null}
              </div>
            </div>
          ) : null}
        </header>
        {action === "book" && canBook ? (
          <Card className="mx-4 mt-4 sm:mx-6">
            <CardHeader className="flex-row items-center justify-between">
              <CardTitle>Выбор участника и предмета</CardTitle>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setAction(undefined)}
              >
                Закрыть форму
              </Button>
            </CardHeader>
            {bookingOptions.length > 0 ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (bookingOptions.some((option) => option.href === booking))
                    void navigate(booking, { state: returnState });
                }}
              >
                <label className="grid gap-1 text-sm font-semibold">
                  С кем занятие
                  <select
                    className="max-w-full rounded-lg border border-ink/15 bg-white p-2"
                    value={booking}
                    onChange={(event) => setBooking(event.target.value)}
                    required
                  >
                    <option value="">Выберите участника</option>
                    {bookingOptions.map((option) => (
                      <option key={option.href} value={option.href}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <Button type="submit" disabled={!booking}>
                  Выбрать время
                </Button>
              </form>
            ) : (has("tutor") ? students : student).isPending ? (
              <p className="text-sm text-ink-muted">Загружаем учеников…</p>
            ) : (has("tutor") ? students : student).isError ? (
              <Button
                variant="outline"
                className="self-start"
                onClick={() =>
                  void (has("tutor") ? students : student).refetch()
                }
              >
                Повторить загрузку учеников
              </Button>
            ) : (
              <Button asChild variant="outline" className="self-start">
                <Link
                  to={has("tutor") ? "/app/tutor?tab=invite" : "/app/student"}
                >
                  {has("tutor") ? "Пригласить ученика" : "Мои репетиторы"}
                </Link>
              </Button>
            )}
          </Card>
        ) : null}
        {action === "busy" && canClose ? (
          <div className="mx-4 mt-4 grid gap-2 sm:mx-6">
            <Button
              className="justify-self-end"
              size="sm"
              variant="ghost"
              onClick={() => setAction(undefined)}
            >
              Закрыть форму
            </Button>
            <ManualBlocksCard
              studentId={undefined}
              sourceId={
                calendar.data?.sources.find(
                  (source) => source.kind === "manual",
                )?.id
              }
            />
          </div>
        ) : null}
        {has("parent") ? (
          <div className="px-4 pt-4 sm:px-6 sm:pt-6">
            <ParentPaymentSummary />
          </div>
        ) : null}
        <div className="grid gap-4 p-4 sm:p-6 lg:grid-cols-[minmax(0,1fr)_minmax(15rem,0.34fr)]">
          {me.roles.length > 0 ? (
            <DashboardWeek lessons={activeLessons} />
          ) : null}
          {todos.length > 0 ? (
            <TodoCard todos={todos} />
          ) : (
            <Card className="order-first self-start lg:order-none">
              <CardTitle>Требует внимания</CardTitle>
              <p className="text-sm text-ink-muted">Срочных дел нет</p>
            </Card>
          )}
        </div>
      </div>
      {has("tutor") ? <PaymentSummary /> : null}
    </>
  );
}

function TodoCard({ todos }: { todos: Todo[] }) {
  const returnState = useReturnState();
  return (
    <Card className="order-first self-start lg:order-none">
      <CardHeader>
        <div className="flex items-center gap-2">
          <CardTitle>Требует внимания</CardTitle>
          <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-bold text-brand-600">
            {todos.length}
          </span>
        </div>
      </CardHeader>
      <ul className="flex flex-col divide-y divide-ink/5">
        {todos.map((todo) => (
          <li
            key={todo.id}
            className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0"
          >
            <span className="flex min-w-0 basis-full items-start gap-3">
              <span
                aria-hidden="true"
                className={cn(
                  "mt-0.5 grid size-6 shrink-0 place-items-center rounded-full",
                  todo.urgent
                    ? "bg-accent-500/15 text-accent-500"
                    : "bg-brand-50 text-brand-500",
                )}
              >
                {todo.urgent ? (
                  <TriangleAlert className="size-3.5" />
                ) : (
                  <span className="size-2 rounded-full bg-current" />
                )}
              </span>
              <span>{todo.text}</span>
            </span>
            <Button asChild size="sm" variant="outline">
              <Link to={todo.to} state={returnState}>
                {todo.action}
              </Link>
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
