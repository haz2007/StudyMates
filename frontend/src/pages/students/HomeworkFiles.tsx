import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, fetchWithRefresh } from "@/api/client";
import { unwrap } from "@/api/errors";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";

const MAX_SIZE = 5 * 1024 * 1024;

export function HomeworkFiles({
  studentId,
  homeworkId,
  revision,
}: {
  studentId: string;
  homeworkId: string;
  revision: string | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-lg border border-ink/10 px-3 py-2"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer text-sm font-semibold">
        Вложения
      </summary>
      {open ? (
        <FilesPanel
          key={revision}
          student_id={studentId}
          homework_id={homeworkId}
        />
      ) : null}
    </details>
  );
}

function FilesPanel({
  student_id,
  homework_id,
}: {
  student_id: string;
  homework_id: string;
}) {
  const path = { student_id, homework_id };
  const key = ["homework", student_id, "files", homework_id];
  const cache = useQueryClient();
  const [selection, setSelection] = useState<File>();
  const [validation, setValidation] = useState<string>();
  const [inputVersion, setInputVersion] = useState(0);
  const files = useQuery({
    queryKey: key,
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}/homework/{homework_id}/files", {
          params: { path },
        }),
      ),
  });
  const put = useMutation({
    mutationFn: async (file: File) => {
      const { url } = await unwrap(
        api.POST(
          "/api/students/{student_id}/homework/{homework_id}/files/prepare",
          {
            params: { path },
            body: { name: file.name },
          },
        ),
      );
      const response = await fetchWithRefresh(
        new Request(new URL(url, window.location.origin), {
          method: "PUT",
          body: file,
          credentials: "same-origin",
        }),
      );
      if (!response.ok)
        throw new Error(
          "Не удалось загрузить файл. Обновите список и попробуйте снова.",
        );
    },
    onSuccess: async () => {
      setSelection(undefined);
      setInputVersion((value) => value + 1);
      await cache.invalidateQueries({ queryKey: key });
    },
  });
  if (files.isPending) return <Loading />;
  if (files.error)
    return (
      <QueryError error={files.error} onRetry={() => void files.refetch()} />
    );
  const { assignment, submission, upload_side: uploadSide } = files.data;
  return (
    <div className="mt-3 grid gap-2">
      {assignment ? (
        <a
          className="break-all text-sm font-semibold text-brand-600 underline"
          href={assignment.url}
        >
          Файл задания · {assignment.name}
        </a>
      ) : null}
      {submission ? (
        <a
          className="break-all text-sm font-semibold text-brand-600 underline"
          href={submission.url}
        >
          Файл ответа · {submission.name}
        </a>
      ) : null}
      {!assignment && !submission && !uploadSide ? (
        <EmptyState>Вложений пока нет.</EmptyState>
      ) : null}
      {uploadSide ? (
        <form
          className="grid gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (selection) put.mutate(selection);
          }}
        >
          <Field
            label={uploadSide === "assignment" ? "Файл задания" : "Файл ответа"}
            hint="Один файл до 5 МБ"
            error={validation}
          >
            <Input
              key={inputVersion}
              type="file"
              onChange={(event) => {
                const next = event.target.files?.[0];
                const error =
                  next && (next.size === 0 || next.size > MAX_SIZE)
                    ? "Выберите непустой файл до 5 МБ."
                    : undefined;
                setValidation(error);
                setSelection(error ? undefined : next);
              }}
            />
          </Field>
          <FormError error={put.error} />
          <Button
            type="submit"
            className="justify-self-start"
            size="sm"
            disabled={!selection || put.isPending}
          >
            Прикрепить файл
          </Button>
        </form>
      ) : null}
    </div>
  );
}
