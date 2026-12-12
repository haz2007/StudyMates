import {
  Baby,
  CalendarClock,
  CalendarDays,
  CalendarRange,
  ChevronRight,
  GraduationCap,
  Send,
  ShieldCheck,
  TriangleAlert,
  UserPlus,
  UserRound,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { useInvitations } from "@/api/invitations";
import { useLessons } from "@/api/lessons";
import { useCalendar } from "@/api/schedule";
import { useChildren, useStudent, useTutorStudents } from "@/api/students";
import type { Role } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { preferredRole, ROLES } from "@/features/activeRole";
import { useCurrentUser } from "@/features/currentUser";
import { plural, ROLE_LABELS } from "@/lib/format";
import { LESSON_STATUS, lessonWhen } from "@/lib/lessons";
import { allows } from "@/lib/permissions";
import { cn } from "@/lib/utils";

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

/**
 * /app: the home of the account. What needs doing first, then a way into every
 * section, grouped by role; the role used last time comes first.
 */
export function DashboardPage() {
  const me = useCurrentUser();
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const [action, setAction] = useState<"book" | "busy">();
  const [booking, setBooking] = useState("");
  const has = (role: Role) => me.roles.includes(role);

  const calendar = useCalendar(undefined);
  const invitations = useInvitations();
  const students = useTutorStudents(has("tutor"));
  const student = useStudent(me.student?.id);
  const children = useChildren(has("parent"));
  const [ahead] = useState(() => ({
    start: new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString(),
    now: Date.now(),
    end: new Date(Date.now() + 90 * 24 * 60 * 60 * 1000).toISOString(),
  }));
  const lessons = useLessons({ start: ahead.start, end: ahead.end });
  const activeLessons = (lessons.data ?? []).filter(
    (lesson) => lesson.status === "requested" || lesson.status === "confirmed",
  );
  const canBook = has("tutor") || Boolean(student.data?.tutorings.length);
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
      to: "/app/tutor?tab=lessons",
      action: "Открыть",
      urgent: true,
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

  const first = preferredRole(me.roles);
  const roles = ROLES.filter(has).sort(
    (a, b) => Number(b === first) - Number(a === first),
  );

  const roleTiles: Record<Role, ReactNode> = {
    tutor: (
      <>
        <Tile
          to="/app/tutor"
          icon={Users}
          title="Ученики"
          description="Предметы, цены и длительность занятий"
          meta={count(students.data?.length, ["ученик", "ученика", "учеников"])}
        />
        <Tile
          to="/app/tutor?tab=lessons"
          icon={CalendarRange}
          title="Занятия"
          description="Заявки, подтверждённые занятия, переносы"
          meta={
            lessons.data === undefined
              ? undefined
              : upcoming.length === 0
                ? "Впереди занятий нет"
                : `${upcoming.length} впереди`
          }
        />
        <Tile
          to="/app/tutor?tab=invite"
          icon={UserPlus}
          title="Пригласить ученика"
          description="Ссылка или письмо с вашими условиями"
        />
        <Tile
          to="/app/tutor?tab=invitations"
          icon={Send}
          title="Приглашения"
          description="Кто уже принял, а кто ещё нет"
          meta={invitations.data ? waiting(sentByTutor) : undefined}
        />
      </>
    ),
    student: (
      <>
        <Tile
          to="/app/student"
          icon={GraduationCap}
          title="Репетиторы"
          description="С кем и по каким предметам вы занимаетесь"
          meta={count(student.data?.tutorings.length, [
            "репетитор",
            "репетитора",
            "репетиторов",
          ])}
        />
        <Tile
          to="/app/student?tab=lessons"
          icon={CalendarRange}
          title="Занятия"
          description="Запись к репетитору, переносы и отмены"
          meta={
            lessons.data === undefined
              ? undefined
              : upcoming.length === 0
                ? "Впереди занятий нет"
                : `${upcoming.length} впереди`
          }
        />
        <Tile
          to="/app/student?tab=parents"
          icon={ShieldCheck}
          title="Родители"
          description="Кто из родителей что видит"
          meta={count(guardians?.length, ["родитель", "родителя", "родителей"])}
        />
        <Tile
          to="/app/student?tab=invitations"
          icon={Send}
          title="Приглашения"
          description="Отправленные родителям"
          meta={invitations.data ? waiting(sentToParents) : undefined}
        />
      </>
    ),
    parent: (
      <>
        <Tile
          to="/app/parent"
          icon={Users}
          title="Дети"
          description="Их репетиторы и ваш доступ к учёбе"
          meta={count(children.data?.length, ["ребёнок", "ребёнка", "детей"])}
        />
        <Tile
          to="/app/parent?tab=add"
          icon={Baby}
          title="Добавить ребёнка"
          description="Профиль для ребёнка без своего аккаунта"
        />
      </>
    ),
  };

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
                to={
                  nextLesson.tutor_id === me.id
                    ? "/app/tutor?tab=lessons"
                    : me.student?.id === nextLesson.student_id
                      ? "/app/student?tab=lessons"
                      : `/app/students/${nextLesson.student_id}?tab=lessons`
                }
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
        {action === "book" ? (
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
                    void navigate(booking);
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
            ) : students.isPending ? (
              <p className="text-sm text-ink-muted">Загружаем учеников…</p>
            ) : students.isError ? (
              <Button
                variant="outline"
                className="self-start"
                onClick={() => void students.refetch()}
              >
                Повторить загрузку учеников
              </Button>
            ) : (
              <Button asChild variant="outline" className="self-start">
                <Link to="/app/tutor?tab=invite">Пригласить ученика</Link>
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
        <div className="grid gap-4 p-4 sm:p-6 lg:grid-cols-[minmax(0,1fr)_minmax(15rem,0.34fr)]">
          {roles.length > 0 ? <DashboardWeek lessons={activeLessons} /> : null}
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
      <details className="rounded-2xl border border-ink/10 bg-white p-4">
        <summary className="cursor-pointer font-bold">Все разделы</summary>
        <div className="mt-4 grid gap-5">
          {roles.map((role) => (
            <Section key={role} title={ROLE_LABELS[role]}>
              {roleTiles[role]}
            </Section>
          ))}
          <Section title="Расписание и профиль">
            <Tile
              to="/app/schedule"
              icon={CalendarDays}
              title="Расписание пар"
              description="Пары и другие занятия по неделям"
              meta={
                sources === undefined
                  ? undefined
                  : sources.length === 0
                    ? "Ещё не добавлено"
                    : `${sources.length} ${plural(sources.length, ["источник", "источника", "источников"])}`
              }
            />
            <Tile
              to="/app/schedule/rules"
              icon={CalendarClock}
              title="Свободное время"
              description="Когда можно заниматься с учётом дороги и ваших правил"
              meta={
                rules === undefined
                  ? undefined
                  : rules.length === 0
                    ? "Правил пока нет"
                    : `${rules.length} ${plural(rules.length, ["правило", "правила", "правил"])}`
              }
            />
            <Tile
              to="/app/profile"
              icon={UserRound}
              title="Профиль"
              description="Имя, часовой пояс и роли"
              meta={
                me.roles.length < ROLES.length
                  ? "Можно добавить роль"
                  : undefined
              }
            />
          </Section>
        </div>
      </details>
    </>
  );
}

/** "3 ученика", "Пока никого"; nothing while the list loads. */
function count(
  value: number | undefined,
  forms: [string, string, string],
): string | undefined {
  if (value === undefined) return undefined;
  return value === 0 ? "Пока никого" : `${value} ${plural(value, forms)}`;
}

function waiting(value: number): string {
  return value === 0
    ? "Ничего не ждёт ответа"
    : `${value} ${plural(value, ["ждёт", "ждут", "ждут"])} ответа`;
}

function TodoCard({ todos }: { todos: Todo[] }) {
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
              <Link to={todo.to}>{todo.action}</Link>
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-base font-extrabold tracking-tight text-ink">
        {title}
      </h2>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {children}
      </div>
    </section>
  );
}

function Tile({
  to,
  icon: Icon,
  title,
  description,
  meta,
}: {
  to: string;
  icon: LucideIcon;
  title: string;
  description: string;
  meta?: string;
}) {
  return (
    <Link
      to={to}
      className="group flex items-center gap-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-ink/10 transition-[translate,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-md hover:ring-brand-300/60 focus-visible:ring-3 focus-visible:ring-brand-300 focus-visible:outline-none active:translate-y-0"
    >
      <span
        aria-hidden="true"
        className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-500 transition-colors group-hover:bg-brand-500 group-hover:text-white"
      >
        <Icon className="size-5" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="font-bold">{title}</span>
        <span className="text-sm text-ink-muted">{description}</span>
        {meta ? (
          <span className="mt-1 text-xs font-semibold text-brand-600">
            {meta}
          </span>
        ) : null}
      </span>
      <ChevronRight
        aria-hidden="true"
        className="size-5 shrink-0 text-ink-muted transition-transform group-hover:translate-x-0.5"
      />
    </Link>
  );
}
