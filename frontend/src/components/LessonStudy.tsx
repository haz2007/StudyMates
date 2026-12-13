import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { unwrap } from "@/api/errors";
import type { components } from "@/api/schema";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { fieldClasses, Select } from "@/components/ui/input";

type Kind = components["schemas"]["LessonEntryKind"];
type Change = { kind: Kind; text: string } | { entryId: string };

const LABELS: Record<Kind, string> = {
  topic: "Непонятная тема",
  note: "Заметка репетитора",
  feedback: "Отзыв о занятии",
};

export function LessonStudy({ lessonId }: { lessonId: string }) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-lg border border-ink/10 px-3 py-2"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer text-sm font-semibold">
        Темы, заметки и отзывы
      </summary>
      {open ? <LessonStudyContent lessonId={lessonId} /> : null}
    </details>
  );
}

function LessonStudyContent({ lessonId }: { lessonId: string }) {
  const cache = useQueryClient();
  const key = ["lesson-study", lessonId];
  const path = { lesson_id: lessonId };
  const study = useQuery({
    queryKey: key,
    queryFn: () =>
      unwrap(api.GET("/api/lessons/{lesson_id}/study", { params: { path } })),
  });
  const save = useMutation({
    mutationFn: (change: Change) =>
      "entryId" in change
        ? unwrap(
            api.POST("/api/lessons/{lesson_id}/study/{entry_id}/resolve", {
              params: { path: { ...path, entry_id: change.entryId } },
            }),
          )
        : unwrap(
            api.POST("/api/lessons/{lesson_id}/study", {
              params: { path },
              body: change,
            }),
          ),
    onSuccess: () =>
      Promise.all([
        cache.invalidateQueries({ queryKey: key }),
        cache.invalidateQueries({ queryKey: ["lesson-study", "open-topics"] }),
      ]),
  });
  const [kind, setKind] = useState<Kind>();
  const [text, setText] = useState("");

  if (study.isPending) return <Loading />;
  if (study.error)
    return (
      <QueryError error={study.error} onRetry={() => void study.refetch()} />
    );
  const { entries, writable, can_resolve: canResolve } = study.data;
  const selected = kind && writable.includes(kind) ? kind : writable[0];

  return (
    <div className="mt-3 grid gap-3">
      {entries.length ? (
        <ul className="grid gap-2">
          {entries.map((entry) => (
            <li
              key={entry.id}
              className="grid gap-1 rounded-lg bg-surface p-3 text-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <strong>{LABELS[entry.kind]}</strong>
                {entry.by_parent ? <Badge>От родителя</Badge> : null}
                {entry.kind === "topic" ? (
                  <Badge tone={entry.resolved_at ? "success" : "neutral"}>
                    {entry.resolved_at ? "Разобрали" : "Нужно разобрать"}
                  </Badge>
                ) : null}
              </div>
              <p className="break-words whitespace-pre-wrap">{entry.text}</p>
              {canResolve && entry.kind === "topic" && !entry.resolved_at ? (
                <Button
                  type="button"
                  className="justify-self-start"
                  variant="outline"
                  size="sm"
                  disabled={save.isPending}
                  onClick={() => save.mutate({ entryId: entry.id })}
                >
                  Отметить разобранной
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState>Пока нет записей по занятию.</EmptyState>
      )}
      <FormError error={save.error} />
      {selected ? (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (text.trim())
              save.mutate(
                { kind: selected, text },
                { onSuccess: () => setText("") },
              );
          }}
        >
          <Field label="Тип записи">
            <Select
              value={selected}
              onChange={(event) =>
                setKind(writable.find((item) => item === event.target.value))
              }
            >
              {writable.map((item) => (
                <option value={item} key={item}>
                  {LABELS[item]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Текст записи">
            <textarea
              className={fieldClasses}
              rows={3}
              maxLength={4000}
              required
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </Field>
          <Button
            type="submit"
            className="justify-self-start"
            size="sm"
            disabled={save.isPending || !text.trim()}
          >
            Добавить запись
          </Button>
        </form>
      ) : null}
    </div>
  );
}
