import { Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import {
  useCalendar,
  useCreateTemplate,
  useReplaceTemplate,
  useUpdateSource,
} from "@/api/schedule";
import type { CalendarOut, SourceOut, WeekParity } from "@/api/types";
import { BackLink } from "@/components/ui/back-link";
import { useReturnTo } from "@/features/returnTo";
import { PageHeader } from "@/components/AppLayout";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { allows } from "@/lib/permissions";
import { WEEK_LABELS, WEEKDAYS } from "@/lib/schedule";
import {
  draftOf,
  emptyDraft,
  newBreak,
  newEntry,
  parseDraft,
  type BreakDraft,
  type DraftErrors,
  type EntryDraft,
  type TemplateDraft,
} from "@/lib/templateDraft";

const ONLINE = "online";
const ROW_ERROR = "text-xs font-semibold text-red-700";

/** /app/schedule/template/new and /app/schedule/template/:sourceId (?student=…). */
export function TemplateEditorPage() {
  const { sourceId } = useParams();
  const [params] = useSearchParams();
  const studentId = params.get("student") ?? undefined;
  const calendar = useCalendar(studentId);

  const schedulePath = studentId
    ? `/app/students/${studentId}/schedule`
    : "/app/schedule";
  const { to: returnHref, contextual } = useReturnTo(
    `${schedulePath}?tab=sources`,
  );
  const back = (
    <BackLink to={returnHref} label={contextual ? "Назад" : "К источникам"} />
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
  const source =
    sourceId && sourceId !== "new"
      ? calendar.data.sources.find((item) => item.id === sourceId)
      : undefined;
  const missing = sourceId !== "new" && source?.kind !== "template";
  if (missing || !allows(calendar.data.allowed_actions, "calendar.manage")) {
    return (
      <>
        {back}
        <EmptyState>Шаблон не найден или у вас нет прав его менять.</EmptyState>
      </>
    );
  }

  return (
    <>
      {back}
      <PageHeader
        title={source ? source.name : "Новый шаблон пар"}
        description="Пары повторяются каждую неделю или через неделю — по чётным и нечётным неделям — с начала до конца семестра, кроме перерывов."
      />
      <TemplateForm
        key={source?.id ?? "new"}
        calendar={calendar.data}
        source={source}
        studentId={studentId}
        schedulePath={returnHref}
      />
    </>
  );
}

function TemplateForm({
  calendar,
  source,
  studentId,
  schedulePath,
}: {
  calendar: CalendarOut;
  source: SourceOut | undefined;
  studentId: string | undefined;
  schedulePath: string;
}) {
  const navigate = useNavigate();
  const create = useCreateTemplate(studentId);
  const replace = useReplaceTemplate(source?.id ?? "");
  const rename = useUpdateSource();
  const [draft, setDraft] = useState<TemplateDraft>(() =>
    source ? draftOf(source) : emptyDraft(),
  );
  const [errors, setErrors] = useState<DraftErrors>({});
  const pending = create.isPending || replace.isPending || rename.isPending;

  const set = (changes: Partial<TemplateDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));
  const setEntry = (key: string, changes: Partial<EntryDraft>) =>
    set({
      entries: draft.entries.map((entry) =>
        entry.key === key ? { ...entry, ...changes } : entry,
      ),
    });
  const setBreak = (key: string, changes: Partial<BreakDraft>) =>
    set({
      breaks: draft.breaks.map((pause) =>
        pause.key === key ? { ...pause, ...changes } : pause,
      ),
    });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const parsed = parseDraft(draft);
    setErrors(parsed.errors ?? {});
    if (!parsed.body) return;
    const { name, ...template } = parsed.body;
    try {
      if (!source) {
        await create.mutateAsync({
          ...template,
          name,
          timezone: calendar.timezone,
        });
      } else {
        if (name !== source.name) {
          await rename.mutateAsync({ id: source.id, body: { name } });
        }
        await replace.mutateAsync(template);
      }
      void navigate(schedulePath);
    } catch {
      // The error is shown by FormError below.
    }
  }

  // A class held online has no place: it is a choice in the same list.
  const placeOptions = [
    <option key="" value="">
      —
    </option>,
    ...calendar.places.map((place) => (
      <option key={place.id} value={place.id}>
        {place.name}
      </option>
    )),
  ];

  return (
    <form
      onSubmit={(event) => void submit(event)}
      noValidate
      className="flex flex-col gap-6"
    >
      <Card>
        <CardHeader>
          <CardTitle>Семестр</CardTitle>
          <CardDescription>
            Время пар — в часовом поясе {source?.timezone ?? calendar.timezone}.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Field label="Название" error={errors.name}>
            <Input
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Начало семестра" error={errors.term}>
              <Input
                type="date"
                value={draft.term_start}
                onChange={(event) => set({ term_start: event.target.value })}
              />
            </Field>
            <Field label="Конец семестра">
              <Input
                type="date"
                value={draft.term_end}
                onChange={(event) => set({ term_end: event.target.value })}
              />
            </Field>
            <Field
              label="Нечётная неделя"
              hint="Любой день первой нечётной недели. Пусто — неделя начала семестра."
            >
              <Input
                type="date"
                value={draft.parity_anchor}
                onChange={(event) => set({ parity_anchor: event.target.value })}
              />
            </Field>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Пары</CardTitle>
        </CardHeader>
        <CardContent>
          {draft.entries.length === 0 ? (
            <EmptyState>Пар пока нет.</EmptyState>
          ) : (
            <ul className="flex flex-col gap-3">
              {draft.entries.map((entry, index) => (
                <li
                  key={entry.key}
                  aria-label={`Пара ${index + 1}`}
                  className="grid gap-3 rounded-xl border border-ink/10 p-3 sm:grid-cols-6"
                >
                  <Field label="День">
                    <Select
                      value={entry.weekday}
                      onChange={(event) =>
                        setEntry(entry.key, {
                          weekday: Number(event.target.value),
                        })
                      }
                    >
                      {WEEKDAYS.map((day, weekday) => (
                        <option key={day} value={weekday}>
                          {day}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Начало">
                    <Input
                      type="time"
                      value={entry.starts_at}
                      onChange={(event) =>
                        setEntry(entry.key, { starts_at: event.target.value })
                      }
                    />
                  </Field>
                  <Field label="Конец">
                    <Input
                      type="time"
                      value={entry.ends_at}
                      onChange={(event) =>
                        setEntry(entry.key, { ends_at: event.target.value })
                      }
                    />
                  </Field>
                  <Field label="Недели">
                    <Select
                      value={entry.weeks}
                      onChange={(event) =>
                        setEntry(entry.key, {
                          weeks: event.target.value as WeekParity,
                        })
                      }
                    >
                      {Object.entries(WEEK_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Предмет">
                    <Input
                      value={entry.title}
                      placeholder="Матанализ"
                      onChange={(event) =>
                        setEntry(entry.key, { title: event.target.value })
                      }
                    />
                  </Field>
                  <div className="flex items-end gap-2">
                    <Field label="Место">
                      <Select
                        value={entry.online ? ONLINE : entry.place_id}
                        onChange={(event) => {
                          const online = event.target.value === ONLINE;
                          setEntry(entry.key, {
                            online,
                            place_id: online ? "" : event.target.value,
                          });
                        }}
                      >
                        {placeOptions}
                        <option value={ONLINE}>Онлайн</option>
                      </Select>
                    </Field>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="mb-1"
                      aria-label={`Удалить пару ${index + 1}`}
                      onClick={() =>
                        set({
                          entries: draft.entries.filter(
                            (item) => item.key !== entry.key,
                          ),
                        })
                      }
                    >
                      <Trash2 aria-hidden="true" />
                    </Button>
                  </div>
                  {errors.entries?.[entry.key] ? (
                    <p className={`${ROW_ERROR} sm:col-span-6`}>
                      {errors.entries[entry.key]}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          <Button
            type="button"
            variant="outline"
            className="self-start"
            onClick={() =>
              set({
                entries: [
                  ...draft.entries,
                  newEntry(draft.entries.at(-1)?.weekday ?? 0),
                ],
              })
            }
          >
            <Plus aria-hidden="true" />
            Добавить пару
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Перерывы</CardTitle>
          <CardDescription>
            Каникулы, сессия, праздники — дни без пар. Обе даты включительно.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {draft.breaks.map((pause, index) => (
            <div
              key={pause.key}
              aria-label={`Перерыв ${index + 1}`}
              role="group"
              className="grid gap-3 rounded-xl border border-ink/10 p-3 sm:grid-cols-[1fr_1fr_2fr_auto] sm:items-end"
            >
              <Field label="С">
                <Input
                  type="date"
                  value={pause.start_date}
                  onChange={(event) =>
                    setBreak(pause.key, { start_date: event.target.value })
                  }
                />
              </Field>
              <Field label="По">
                <Input
                  type="date"
                  value={pause.end_date}
                  onChange={(event) =>
                    setBreak(pause.key, { end_date: event.target.value })
                  }
                />
              </Field>
              <Field label="Название">
                <Input
                  value={pause.title}
                  placeholder="Зимняя сессия"
                  onChange={(event) =>
                    setBreak(pause.key, { title: event.target.value })
                  }
                />
              </Field>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="mb-1"
                aria-label={`Удалить перерыв ${index + 1}`}
                onClick={() =>
                  set({
                    breaks: draft.breaks.filter(
                      (item) => item.key !== pause.key,
                    ),
                  })
                }
              >
                <Trash2 aria-hidden="true" />
              </Button>
              {errors.breaks?.[pause.key] ? (
                <p className={`${ROW_ERROR} sm:col-span-4`}>
                  {errors.breaks[pause.key]}
                </p>
              ) : null}
            </div>
          ))}
          <Button
            type="button"
            variant="outline"
            className="self-start"
            onClick={() => set({ breaks: [...draft.breaks, newBreak()] })}
          >
            <Plus aria-hidden="true" />
            Добавить перерыв
          </Button>
        </CardContent>
      </Card>

      <FormError error={create.error ?? replace.error ?? rename.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={pending}>
          {pending ? "Сохраняем…" : "Сохранить"}
        </Button>
        <Button asChild variant="ghost">
          <Link to={schedulePath}>Отмена</Link>
        </Button>
      </div>
    </form>
  );
}
