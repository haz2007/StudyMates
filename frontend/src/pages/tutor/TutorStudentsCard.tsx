import { CalendarSearch, Pencil } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { useReturnState } from "@/features/returnTo";
import { useTutorStudents, useUpdateTutoring } from "@/api/students";
import type { TutorStudentItem } from "@/api/types";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { TermsFields } from "@/components/TermsFields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { LESSON_FORMAT_LABELS, formatDuration } from "@/lib/format";
import { formatRubles } from "@/lib/money";
import { parseTerms, termsToDraft, type TermsErrors } from "@/lib/terms";

export function TutorStudentsCard({
  subjects,
}: {
  subjects: readonly string[];
}) {
  const { data, isPending, error, refetch } = useTutorStudents();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Ученики</CardTitle>
      </CardHeader>
      {isPending ? (
        <Loading />
      ) : error ? (
        <QueryError error={error} onRetry={() => void refetch()} />
      ) : data.length === 0 ? (
        <EmptyState>
          Учеников пока нет. Создайте приглашение ниже и отправьте ссылку.
        </EmptyState>
      ) : (
        <ul className="flex flex-col divide-y divide-ink/5">
          {data.map((item) => (
            <TutoringRow key={item.id} item={item} subjects={subjects} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function TutoringRow({
  item,
  subjects,
}: {
  item: TutorStudentItem;
  subjects: readonly string[];
}) {
  const returnState = useReturnState();
  const [editing, setEditing] = useState(false);

  return (
    <li className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Link
          to={`/app/students/${item.student.id}`}
          className="font-bold hover:text-brand-500"
        >
          {item.student.full_name}
        </Link>
        {item.student.has_account ? null : (
          <Badge title="Профилем управляет родитель">без аккаунта</Badge>
        )}
        <span className="text-sm text-ink-muted">
          {item.subject} · {formatRubles(item.price_kopecks)} ·{" "}
          {formatDuration(item.duration_minutes)} ·{" "}
          {LESSON_FORMAT_LABELS[item.format]}
        </span>
        {editing ? null : (
          <div className="ml-auto flex gap-1">
            <Button asChild variant="ghost" size="sm">
              <Link
                to={`/app/schedule/rules?tutoring=${item.id}`}
                state={returnState}
              >
                <CalendarSearch aria-hidden="true" />
                Свободное время
              </Link>
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
              <Pencil aria-hidden="true" />
              Условия
            </Button>
          </div>
        )}
      </div>
      {editing ? (
        <EditTermsForm
          item={item}
          subjects={subjects}
          onDone={() => setEditing(false)}
        />
      ) : null}
    </li>
  );
}

function EditTermsForm({
  item,
  subjects,
  onDone,
}: {
  item: TutorStudentItem;
  subjects: readonly string[];
  onDone: () => void;
}) {
  const update = useUpdateTutoring();
  const [draft, setDraft] = useState(() => termsToDraft(item));
  const [errors, setErrors] = useState<TermsErrors>({});

  function submit(event: FormEvent) {
    event.preventDefault();
    const parsed = parseTerms(draft);
    setErrors(parsed.errors ?? {});
    if (!parsed.terms) return;
    update.mutate({ id: item.id, ...parsed.terms }, { onSuccess: onDone });
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      className="flex flex-col gap-4 rounded-xl bg-surface p-4"
    >
      <FormError error={update.error} />
      <TermsFields
        value={draft}
        onChange={setDraft}
        errors={errors}
        subjects={subjects}
      />
      <p className="text-xs text-ink-muted">
        Новые условия действуют для будущих занятий.
      </p>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={update.isPending}>
          Сохранить
        </Button>
        <Button variant="ghost" size="sm" onClick={onDone}>
          Отмена
        </Button>
      </div>
    </form>
  );
}
