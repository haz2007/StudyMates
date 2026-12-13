import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import {
  useAvailability,
  useCalendar,
  useReplaceRules,
  type BusyRange,
  type CalendarOwner,
} from "@/api/schedule";
import { useStudent, useTutorStudents } from "@/api/students";
import type {
  AvailabilityOut,
  CalendarOut,
  LessonFormat,
  RuleIn,
  RuleKind,
  SlotOut,
} from "@/api/types";
import { BackLink } from "@/components/ui/back-link";
import { useReturnTo } from "@/features/returnTo";
import { PageHeader } from "@/components/AppLayout";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { TabCount, Tabs } from "@/components/ui/tabs";
import { useCurrentUser } from "@/features/currentUser";
import {
  browserTimeZone,
  formatSlot,
  LESSON_FORMAT_LABELS,
} from "@/lib/format";
import { allows } from "@/lib/permissions";
import {
  draftErrors,
  newRule,
  reasonText,
  RULE_KINDS,
  RULE_LABELS,
  toDrafts,
  toRules,
  type RuleDraft,
} from "@/lib/rules";

import { RuleCard } from "./RuleCard";

import { ScheduleTabLink } from "./ScheduleTabLink";

const AvailabilityCalendar = lazy(() =>
  import("./AvailabilityCalendar").then((module) => ({
    default: module.AvailabilityCalendar,
  })),
);

const DURATIONS = [30, 45, 60, 90, 120];
const PREVIEW_DELAY_MS = 400;

/** `value` once it has stayed the same for `delay` ms while `ok`; until then the last such. */
function useSettled<T>(value: T, ok: boolean, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    if (!ok) return;
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, ok, delay]);
  return settled;
}

/** /app/schedule/rules — your rules; `?student=` a student's; `?tutoring=` picks a student. */
export function RulesPage() {
  const [params] = useSearchParams();
  const studentId = params.get("student") ?? undefined;
  const calendar = useCalendar(studentId);
  const student = useStudent(studentId);

  const schedulePath = studentId
    ? `/app/students/${studentId}/schedule`
    : "/app/schedule";
  const { to: returnHref, contextual } = useReturnTo(schedulePath);
  const back = (
    <BackLink to={returnHref} label={contextual ? "Назад" : "К расписанию"} />
  );

  if (calendar.isPending) return <Loading />;
  if (calendar.error) {
    return (
      <>
        {back}
        <QueryError
          error={calendar.error}
          onRetry={() => void calendar.refetch()}
        />
      </>
    );
  }
  const title = student.data
    ? `Правила: ${student.data.full_name}`
    : studentId
      ? "Правила ученика"
      : "Правила и свободное время";

  return (
    <>
      {back}
      <PageHeader
        title={title}
        description="Правила решают, когда можно заниматься. Обязательные закрывают время, желательные только снижают оценку слота. Превью ниже меняется сразу, сохранять для этого не нужно."
      />
      <RulesEditor
        key={studentId ?? "me"}
        calendar={calendar.data}
        studentId={studentId}
        initialTutoring={params.get("tutoring")}
      />
    </>
  );
}

function RulesEditor({
  calendar,
  studentId,
  initialTutoring,
}: {
  calendar: CalendarOut;
  studentId: CalendarOwner;
  initialTutoring: string | null;
}) {
  const me = useCurrentUser();
  const canManage = allows(calendar.allowed_actions, "calendar.manage");
  const save = useReplaceRules(studentId);
  const [drafts, setDrafts] = useState(() => toDrafts(calendar.rules));
  const [savedJson, setSavedJson] = useState(() =>
    JSON.stringify(toRules(toDrafts(calendar.rules))),
  );
  const errors = draftErrors(drafts);

  // Students of a tutor, to see the time that suits both: only on your own calendar.
  const isTutor = me.roles.includes("tutor") && studentId === undefined;
  const tutorings = useTutorStudents(isTutor);
  const [tutoringId, setTutoringId] = useState(initialTutoring ?? "");
  const tutoring = tutorings.data?.find((item) => item.id === tutoringId);

  // This week until the calendar says otherwise: the preview runs on the rules tab too.
  const [range, setRange] = useState<BusyRange | null>(comingWeek);
  // Unset: the length and format agreed with the chosen student, or an hour online.
  const [durationChoice, setDuration] = useState<number | null>(null);
  const [formatChoice, setFormat] = useState<LessonFormat | null>(null);
  const duration = durationChoice ?? tutoring?.duration_minutes ?? 60;
  const format = formatChoice ?? tutoring?.format ?? "online";
  const [explainAt, setExplainAt] = useState<string | null>(null);

  // The preview follows the rules being edited, once they are valid and typing pauses.
  const rulesJson = JSON.stringify(toRules(drafts));
  const dirty = rulesJson !== savedJson;
  const settledJson = useSettled(rulesJson, errors === null, PREVIEW_DELAY_MS);
  const previewRules = useMemo(
    () => JSON.parse(settledJson) as RuleIn[],
    [settledJson],
  );

  const request = useMemo(() => {
    if (!range) return null;
    const inRange =
      explainAt && explainAt >= range.start && explainAt < range.end;
    return {
      ...range,
      duration_minutes: duration,
      format,
      step_minutes: 30 as const,
      rules: canManage ? previewRules : null,
      tutoring_id: tutoring ? tutoring.id : null,
      explain_at: inRange ? explainAt : null,
    };
  }, [range, duration, format, canManage, previewRules, tutoring, explainAt]);
  const availability = useAvailability(studentId, request);
  const partnerName = tutoring ? tutoring.student.full_name : null;

  const flagged = new Set(
    (availability.data?.explanation?.reasons ?? [])
      .filter((reason) => reason.side === "own" && reason.rule_index !== null)
      .map((reason) => reason.rule_index),
  );

  function add(kind: RuleKind) {
    setDrafts([...drafts, newRule(kind)]);
  }

  function submit() {
    if (errors) return;
    save.mutate(toRules(drafts), {
      onSuccess: (rules) => {
        setDrafts(toDrafts(rules));
        setSavedJson(JSON.stringify(toRules(toDrafts(rules))));
      },
    });
  }

  const freeTime = (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Свободное время</CardTitle>
          <CardDescription>
            Когда можно провести занятие с учётом пар и правил. Нажмите на время
            в календаре, чтобы узнать, почему туда можно или нельзя.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-3">
            {isTutor ? (
              <Field label="С учеником">
                <Select
                  value={tutoringId}
                  onChange={(event) => {
                    setTutoringId(event.target.value);
                    setDuration(null);
                    setFormat(null);
                  }}
                >
                  <option value="">— только моё время —</option>
                  {(tutorings.data ?? []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.student.full_name}, {item.subject}
                    </option>
                  ))}
                </Select>
              </Field>
            ) : null}
            <Field label="Длительность">
              <Select
                value={duration}
                onChange={(event) => setDuration(Number(event.target.value))}
              >
                {[...new Set([...DURATIONS, duration])]
                  .sort((a, b) => a - b)
                  .map((minutes) => (
                    <option key={minutes} value={minutes}>
                      {minutes} мин
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label="Формат">
              <Select
                value={format}
                onChange={(event) =>
                  setFormat(event.target.value as LessonFormat)
                }
              >
                <option value="online">{LESSON_FORMAT_LABELS.online}</option>
                <option value="offline">{LESSON_FORMAT_LABELS.offline}</option>
              </Select>
            </Field>
          </div>
          {availability.error ? (
            <QueryError
              error={availability.error}
              onRetry={() => void availability.refetch()}
            />
          ) : null}
          <Suspense fallback={<Loading label="Загружаем календарь…" />}>
            <AvailabilityCalendar
              result={availability.data}
              rules={canManage ? previewRules : calendar.rules}
              subjects={calendar.subjects}
              partnerName={partnerName}
              onRange={(next) =>
                setRange((current) =>
                  current?.start === next.start && current.end === next.end
                    ? current
                    : next,
                )
              }
              onPick={setExplainAt}
            />
          </Suspense>
          <p className="text-xs text-ink-muted">
            Время показано в часовом поясе {browserTimeZone()}.
          </p>
          {availability.data ? (
            <Verdict result={availability.data} partnerName={partnerName} />
          ) : null}
          {availability.data ? (
            <BestSlots result={availability.data} onPick={setExplainAt} />
          ) : null}
        </CardContent>
      </Card>
    </>
  );

  const rulesCard = (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Правила</CardTitle>
          <CardDescription>
            {canManage
              ? "Порядок не важен: каждое правило закрывает своё время, а свободно то, что не закрыто ни одним."
              : "Правила меняет владелец календаря."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {drafts.length === 0 ? (
            <EmptyState>
              Правил нет: свободно всё время, кроме занятости из расписания.
            </EmptyState>
          ) : (
            <ul className="flex flex-col gap-3">
              {drafts.map((rule, index) => (
                <RuleCard
                  key={rule.key}
                  rule={rule}
                  index={index}
                  places={calendar.places}
                  disabled={!canManage}
                  error={errors?.[rule.key]}
                  highlighted={flagged.has(index)}
                  onChange={(changed: RuleDraft) =>
                    setDrafts(
                      drafts.map((item) =>
                        item.key === rule.key ? changed : item,
                      ),
                    )
                  }
                  onRemove={() =>
                    setDrafts(drafts.filter((item) => item.key !== rule.key))
                  }
                />
              ))}
            </ul>
          )}
          {canManage ? (
            <>
              <div className="flex flex-wrap items-end gap-2">
                <Field label="Добавить правило">
                  <Select
                    value=""
                    onChange={(event) => add(event.target.value as RuleKind)}
                  >
                    <option value="" disabled>
                      Выберите…
                    </option>
                    {RULE_KINDS.map((kind) => (
                      <option key={kind} value={kind}>
                        {RULE_LABELS[kind]}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
              <FormError error={save.error} />
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  onClick={submit}
                  disabled={!dirty || errors !== null || save.isPending}
                >
                  {save.isPending ? "Сохраняем…" : "Сохранить правила"}
                </Button>
                {dirty ? (
                  <span className="text-sm text-ink-muted">
                    Есть несохранённые изменения
                  </span>
                ) : save.isSuccess ? (
                  <span role="status" className="text-sm text-brand-600">
                    Сохранено
                  </span>
                ) : null}
              </div>
            </>
          ) : null}
        </CardContent>
      </Card>
    </>
  );

  const scheduleHref = studentId
    ? `/app/students/${studentId}/schedule`
    : "/app/schedule";

  return (
    <Tabs
      label="Правила и свободное время"
      beforeTabs={
        <>
          <ScheduleTabLink to={scheduleHref}>Календарь</ScheduleTabLink>
          <ScheduleTabLink to={`${scheduleHref}?tab=sources`}>
            Источники
          </ScheduleTabLink>
          {canManage || calendar.places.length > 0 ? (
            <ScheduleTabLink to={`${scheduleHref}?tab=places`}>
              Места
            </ScheduleTabLink>
          ) : null}
        </>
      }
      tabs={[
        { id: "free", label: "Свободное время", content: freeTime },
        {
          id: "rules",
          label: "Правила",
          badge: dirty ? (
            <span
              title="Есть несохранённые изменения"
              aria-label="есть несохранённые изменения"
              className="size-2 rounded-full bg-accent-500"
            />
          ) : (
            <TabCount value={drafts.length} />
          ),
          content: rulesCard,
        },
      ]}
    />
  );
}

/** Monday to Monday around today, in local time: the week the calendar opens on. */
/** Today and six days on: on a Sunday the preview still has a week ahead of it. */
function comingWeek(): BusyRange {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const end = new Date(start);
  end.setDate(end.getDate() + 7);
  return { start: start.toISOString(), end: end.toISOString() };
}

function Verdict({
  result,
  partnerName,
}: {
  result: AvailabilityOut;
  partnerName: string | null;
}) {
  const verdict = result.explanation;
  if (!verdict) return null;
  const when = formatSlot(verdict.start, verdict.end);
  const hard = verdict.reasons.filter((reason) => reason.hard);
  const soft = verdict.reasons.filter((reason) => !reason.hard);
  return (
    <Alert
      tone={verdict.available ? "info" : "error"}
      className="flex flex-col gap-1"
    >
      <p className="font-bold">
        {when}:{" "}
        {verdict.available
          ? soft.length === 0
            ? "можно, подходит идеально"
            : `можно, штраф ${verdict.penalty}`
          : "нельзя"}
      </p>
      {[...hard, ...soft].length > 0 ? (
        <ul className="list-disc pl-5">
          {[...hard, ...soft].map((reason, index) => (
            <li key={index}>{reasonText(reason, partnerName)}</li>
          ))}
        </ul>
      ) : null}
    </Alert>
  );
}

function byScore(a: SlotOut, b: SlotOut): number {
  return a.penalty - b.penalty || a.start.localeCompare(b.start);
}

function BestSlots({
  result,
  onPick,
}: {
  result: AvailabilityOut;
  onPick: (start: string) => void;
}) {
  const best = [...result.slots].sort(byScore).slice(0, 8);
  return (
    <section aria-labelledby="best-slots" className="flex flex-col gap-2">
      <h3 id="best-slots" className="font-bold">
        Лучшие варианты на этой неделе
        <span className="ml-2 text-sm font-normal text-ink-muted">
          всего {result.slots.length}
          {result.truncated ? "+" : ""}
        </span>
      </h3>
      {best.length === 0 ? (
        <EmptyState>
          На этой неделе нет времени для занятия такой длины.
        </EmptyState>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {best.map((slot) => (
            <li key={slot.start}>
              <Button
                variant="outline"
                size="sm"
                onClick={() => onPick(slot.start)}
              >
                {formatSlot(slot.start, slot.end)}
                {slot.penalty > 0 ? (
                  <Badge tone="warning">−{slot.penalty}</Badge>
                ) : null}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
