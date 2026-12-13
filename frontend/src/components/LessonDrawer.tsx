import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useReturnState } from "@/features/returnTo";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";

import { api } from "@/api/client";
import { unwrap } from "@/api/errors";
import { useHomework } from "@/api/homework";
import { lessonsKey, useCancelLesson, useConfirmLesson } from "@/api/lessons";
import { LessonStudy } from "@/components/LessonStudy";
import { FormError, Loading, QueryError } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useCurrentUser } from "@/features/currentUser";
import { LESSON_FORMAT_LABELS } from "@/lib/format";
import { LESSON_STATUS, lessonWhen } from "@/lib/lessons";

export function LessonDrawer() {
  const [params, setParams] = useSearchParams();
  const id = params.get("lesson");
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (id && dialog.current && !dialog.current.open)
      dialog.current.showModal();
  }, [id]);

  function close() {
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.delete("lesson");
        return next;
      },
      { replace: true },
    );
  }

  if (!id) return null;
  return (
    <dialog
      ref={dialog}
      aria-labelledby="lesson-drawer-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
      className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-lg overflow-y-auto bg-white p-0 text-ink shadow-xl backdrop:bg-ink/35"
    >
      <div className="grid min-h-full content-start gap-5 px-5 pb-5 sm:px-7 sm:pb-7">
        <header className="sticky top-0 z-10 -mx-5 flex items-center justify-between gap-3 border-b border-ink/10 bg-white px-5 py-3 sm:-mx-7 sm:px-7">
          <h2 id="lesson-drawer-title" className="text-xl font-extrabold">
            Занятие
          </h2>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Закрыть карточку"
            onClick={close}
          >
            <X aria-hidden="true" />
          </Button>
        </header>
        <LessonDetails key={id} id={id} />
      </div>
    </dialog>
  );
}

function LessonDetails({ id }: { id: string }) {
  const returnState = useReturnState();
  const me = useCurrentUser();
  const cache = useQueryClient();
  const key = [...lessonsKey, "detail", id];
  const path = { lesson_id: id };
  const details = useQuery({
    queryKey: key,
    queryFn: () =>
      unwrap(api.GET("/api/lessons/{lesson_id}", { params: { path } })),
  });
  const meeting = useMutation({
    mutationFn: (url: string | null) =>
      unwrap(
        api.PUT("/api/lessons/{lesson_id}/meeting", {
          params: { path },
          body: { url },
        }),
      ),
    onSuccess: (data) => cache.setQueryData(key, data),
  });
  const confirm = useConfirmLesson();
  const cancel = useCancelLesson();
  const [edit, setEdit] = useState(false);
  const [linkDraft, setLinkDraft] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  if (details.isPending) return <Loading />;
  if (details.error)
    return (
      <QueryError
        error={details.error}
        onRetry={() => void details.refetch()}
      />
    );

  const {
    lesson,
    meeting_url: url,
    can_edit_meeting: canEdit,
    can_view_homework: canViewHomework,
  } = details.data;
  const status = LESSON_STATUS[lesson.status];
  const canBook = lesson.allowed_actions.includes("lesson.book");
  const canConfirm = lesson.allowed_actions.includes("lesson.confirm");
  const studentHref =
    me.student?.id === lesson.student_id
      ? "/app/student"
      : `/app/students/${lesson.student_id}`;

  return (
    <>
      <section className="grid gap-2 rounded-xl bg-brand-50 p-4">
        <h3 className="text-xl font-extrabold">{lesson.subject}</h3>
        <p className="first-letter:uppercase">
          {lessonWhen(lesson)} · {LESSON_FORMAT_LABELS[lesson.format]}
        </p>
        <p className="text-sm text-ink-muted">
          {lesson.tutor_id === me.id ? lesson.student_name : lesson.tutor_name}
        </p>
        <div className="flex flex-wrap gap-2">
          <Badge tone={status.tone}>{status.label}</Badge>
          {lesson.conflict ? (
            <Badge tone="danger">Пересекается с расписанием</Badge>
          ) : null}
        </div>
      </section>
      {url || canEdit ? (
        <section className="grid gap-2">
          <h3 className="font-bold">Ссылка на встречу</h3>
          <div className="flex flex-wrap gap-2">
            {url ? (
              <Button asChild size="sm">
                <a href={url} target="_blank" rel="noopener noreferrer">
                  Подключиться
                </a>
              </Button>
            ) : null}
            {canEdit ? (
              <Button
                size="sm"
                variant="outline"
                aria-expanded={edit}
                onClick={() => {
                  setLinkDraft(url ?? "");
                  setEdit(!edit);
                }}
              >
                {url ? "Изменить ссылку" : "Добавить ссылку"}
              </Button>
            ) : null}
          </div>
          {edit && canEdit ? (
            <form
              className="grid gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                meeting.mutate(linkDraft.trim() || null, {
                  onSuccess: () => setEdit(false),
                });
              }}
            >
              <Field
                label="HTTPS-ссылка"
                hint="Оставьте поле пустым, чтобы убрать ссылку"
              >
                <Input
                  type="url"
                  maxLength={2048}
                  value={linkDraft}
                  onChange={(event) => setLinkDraft(event.target.value)}
                />
              </Field>
              <Button
                type="submit"
                className="justify-self-start"
                size="sm"
                disabled={meeting.isPending}
              >
                Сохранить ссылку
              </Button>
              <FormError error={meeting.error} />
            </form>
          ) : null}
        </section>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {canConfirm ? (
          <Button
            size="sm"
            disabled={confirm.isPending}
            onClick={() => confirm.mutate(id)}
          >
            Подтвердить
          </Button>
        ) : null}
        {canBook ? (
          <>
            <Button asChild variant="outline" size="sm">
              <Link
                to={`/app/lessons/book/${lesson.tutoring_id}?student=${lesson.student_id}&reschedule=${id}`}
                state={returnState}
              >
                Перенести
              </Link>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              aria-expanded={cancelling}
              onClick={() => setCancelling(!cancelling)}
            >
              {canConfirm ? "Отклонить" : "Отменить"}
            </Button>
          </>
        ) : null}
      </div>
      {cancelling && canBook ? (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            cancel.mutate(
              { id, reason: reason.trim() },
              { onSuccess: () => setCancelling(false) },
            );
          }}
        >
          <Field label="Причина" hint="Необязательно">
            <Input
              maxLength={300}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          <Button
            type="submit"
            variant="destructive"
            size="sm"
            className="justify-self-start"
            disabled={cancel.isPending}
          >
            {canConfirm ? "Отклонить заявку" : "Отменить занятие"}
          </Button>
        </form>
      ) : null}
      <FormError error={confirm.error ?? cancel.error} />
      {lesson.status === "confirmed" || lesson.status === "done" ? (
        <LessonStudy lessonId={id} />
      ) : null}
      {canViewHomework ? (
        <LessonHomework
          id={id}
          studentId={lesson.student_id}
          studentHref={studentHref}
          tutoringId={lesson.tutoring_id}
          isTutor={lesson.tutor_id === me.id}
        />
      ) : null}
    </>
  );
}

function LessonHomework({
  id,
  studentId,
  studentHref,
  tutoringId,
  isTutor,
}: {
  id: string;
  studentId: string;
  studentHref: string;
  tutoringId: string;
  isTutor: boolean;
}) {
  const returnState = useReturnState();
  const homework = useHomework(studentId);
  const items = (homework.data ?? []).filter((item) => item.lesson_id === id);
  const href = `${studentHref}?tab=homework`;
  return (
    <section className="grid gap-2">
      <h3 className="font-bold">Домашние задания</h3>
      {homework.isPending ? (
        <Loading />
      ) : homework.error ? (
        <QueryError
          error={homework.error}
          onRetry={() => void homework.refetch()}
        />
      ) : items.length ? (
        <ul className="grid gap-2">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                to={`${href}&assignment=${item.id}`}
                className="line-clamp-2 text-sm text-brand-600 underline"
              >
                {item.instructions}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-ink-muted">
          К этому занятию пока нет заданий.
        </p>
      )}
      <Button
        asChild
        size="sm"
        variant="outline"
        className="justify-self-start"
      >
        <Link
          state={returnState}
          to={
            isTutor ? `${href}&fromLesson=${id}&tutoring=${tutoringId}` : href
          }
        >
          {isTutor ? "Задать домашнюю работу" : "Все задания"}
        </Link>
      </Button>
    </section>
  );
}
