import { useEffect, useRef, useState, type FormEvent } from "react";

import { useSearchParams } from "react-router";

import { useHomework, useHomeworkAction, type Homework } from "@/api/homework";
import type { StudentDetail } from "@/api/types";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { fieldClasses, Input, Select } from "@/components/ui/input";
import { useCurrentUser } from "@/features/currentUser";
import { formatDateTime } from "@/lib/format";

import { HomeworkFiles } from "./HomeworkFiles";

export function HomeworkCard({ student }: { student: StudentDetail }) {
  const me = useCurrentUser();
  const tutorings = student.tutorings.filter((item) => item.tutor_id === me.id);
  const items = useHomework(student.id);
  const [params] = useSearchParams();

  return (
    <>
      {tutorings.length ? (
        <AssignHomework
          key={params.get("fromLesson")}
          studentId={student.id}
          tutorings={tutorings}
          lessonId={params.get("fromLesson")}
          tutoringId={params.get("tutoring")}
        />
      ) : null}
      <Card>
        <CardTitle>Домашние задания</CardTitle>
        {items.isPending ? (
          <Loading />
        ) : items.error ? (
          <QueryError
            error={items.error}
            onRetry={() => void items.refetch()}
          />
        ) : items.data.length === 0 ? (
          <EmptyState>Домашних заданий пока нет.</EmptyState>
        ) : (
          <ul className="divide-y divide-ink/10">
            {items.data.map((item) => (
              <HomeworkRow
                item={item}
                studentId={student.id}
                highlighted={params.get("assignment") === item.id}
                key={item.id}
              />
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}

function AssignHomework({
  studentId,
  tutorings,
  lessonId,
  tutoringId,
}: {
  studentId: string;
  tutorings: StudentDetail["tutorings"];
  lessonId: string | null;
  tutoringId: string | null;
}) {
  const save = useHomeworkAction(studentId);
  const linkedTutoring = tutorings.find((item) => item.id === tutoringId);
  const [subject, setSubject] = useState(
    linkedTutoring?.id ?? tutorings[0]?.id ?? "",
  );
  const [instructions, setInstructions] = useState("");
  const [due, setDue] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!instructions.trim()) return;
    save.mutate(
      {
        kind: "assign",
        body: {
          tutoring_id: subject,
          lesson_id: linkedTutoring ? lessonId : null,
          instructions,
          due_at: due ? new Date(due).toISOString() : null,
        },
      },
      {
        onSuccess: () => {
          setInstructions("");
          setDue("");
        },
      },
    );
  }

  return (
    <Card>
      <CardTitle>Задать домашнюю работу</CardTitle>
      <form className="grid gap-3" onSubmit={submit}>
        <Field label="Предмет">
          <Select
            value={subject}
            disabled={Boolean(lessonId && linkedTutoring)}
            onChange={(event) => setSubject(event.target.value)}
          >
            {tutorings.map((item) => (
              <option value={item.id} key={item.id}>
                {item.subject}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Что нужно сделать">
          <textarea
            className={fieldClasses}
            required
            rows={3}
            maxLength={10000}
            value={instructions}
            onChange={(event) => setInstructions(event.target.value)}
          />
        </Field>
        <Field label="Срок сдачи" hint="Необязательно">
          <Input
            type="datetime-local"
            value={due}
            onChange={(event) => setDue(event.target.value)}
          />
        </Field>
        <FormError error={save.error} />
        <Button
          type="submit"
          className="justify-self-start"
          disabled={save.isPending || !instructions.trim()}
        >
          Выдать задание
        </Button>
      </form>
    </Card>
  );
}

function HomeworkRow({
  item,
  studentId,
  highlighted,
}: {
  item: Homework;
  studentId: string;
  highlighted: boolean;
}) {
  const anchor = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (highlighted) anchor.current?.focus();
  }, [highlighted]);
  const save = useHomeworkAction(studentId);
  const [text, setText] = useState("");
  const status =
    item.accepted === true
      ? "Принято"
      : item.accepted === false
        ? "На доработке"
        : item.submission
          ? "На проверке"
          : "Выдано";
  const send = (accepted: boolean) => {
    if (!text.trim()) return;
    save.mutate(
      item.can_review
        ? { kind: "review", id: item.id, body: { text, accepted } }
        : { kind: "submit", id: item.id, text },
      { onSuccess: () => setText("") },
    );
  };

  return (
    <li
      ref={anchor}
      tabIndex={highlighted ? -1 : undefined}
      className="grid gap-2 py-4 first:pt-0 last:pb-0"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-bold">{item.subject}</h3>
        <Badge>{status}</Badge>
        {item.due_at ? (
          <span className="text-sm text-ink-muted">
            До {formatDateTime(item.due_at)}
          </span>
        ) : null}
      </div>
      <p className="break-words whitespace-pre-wrap">{item.instructions}</p>
      {item.submission ? (
        <div className="rounded-lg bg-surface p-3 text-sm">
          <strong>
            {item.submitted_by_parent
              ? "Ответ отправил родитель"
              : "Ответ ученика"}
          </strong>
          <p className="break-words whitespace-pre-wrap">{item.submission}</p>
        </div>
      ) : null}
      {item.review ? (
        <div className="rounded-lg bg-brand-50 p-3 text-sm">
          <strong>Комментарий репетитора</strong>
          <p className="break-words whitespace-pre-wrap">{item.review}</p>
        </div>
      ) : null}
      <HomeworkFiles
        studentId={studentId}
        homeworkId={item.id}
        revision={item.submitted_at}
      />
      {item.can_submit || item.can_review ? (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            send(true);
          }}
        >
          <Field
            label={item.can_review ? "Комментарий к проверке" : "Ваш ответ"}
          >
            <textarea
              className={fieldClasses}
              rows={3}
              required
              maxLength={10000}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </Field>
          <FormError error={save.error} />
          <div className="flex flex-wrap gap-2">
            <Button
              type="submit"
              size="sm"
              disabled={save.isPending || !text.trim()}
            >
              {item.can_review ? "Принять" : "Сдать работу"}
            </Button>
            {item.can_review ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={save.isPending || !text.trim()}
                onClick={() => send(false)}
              >
                Вернуть на доработку
              </Button>
            ) : null}
          </div>
        </form>
      ) : null}
    </li>
  );
}
