import { useState, type FormEvent } from "react";

import { useCreateIcs } from "@/api/schedule";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const MAX_FILE_BYTES = 5 * 1024 * 1024;

type Mode = "url" | "file";

export function AddIcsCard({ studentId }: { studentId: string | undefined }) {
  const create = useCreateIcs(studentId);
  const [mode, setMode] = useState<Mode>("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setProblem(null);
    if (mode === "url") {
      if (!url.trim()) return setProblem("Вставьте ссылку на календарь.");
      create.mutate({ url: url.trim() }, { onSuccess: () => setUrl("") });
      return;
    }
    if (!file) return setProblem("Выберите файл .ics.");
    if (file.size > MAX_FILE_BYTES) {
      return setProblem("Файл больше 5 МБ.");
    }
    const content = await file.text();
    create.mutate(
      { content, name: file.name.replace(/\.ics$/i, "") || null },
      { onSuccess: () => setFile(null) },
    );
  }

  const tab = (value: Mode, label: string) => (
    <button
      type="button"
      role="tab"
      aria-selected={mode === value}
      onClick={() => {
        setMode(value);
        setProblem(null);
        create.reset();
      }}
      className={cn(
        "rounded-lg px-3 py-1.5 text-sm font-bold",
        mode === value
          ? "bg-white text-brand-600 shadow-sm"
          : "text-ink-muted hover:text-ink",
      )}
    >
      {label}
    </button>
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>Импорт календаря</CardTitle>
        <CardDescription>
          Ссылка на расписание вуза, Google или Apple календарь в формате
          iCalendar (webcal:// или .ics). Повторы, переносы и отмены
          учитываются, события на весь день и «свободные» не считаются
          занятостью.
        </CardDescription>
      </CardHeader>
      <form onSubmit={(event) => void submit(event)} noValidate>
        <CardContent>
          <div
            role="tablist"
            aria-label="Способ импорта"
            className="flex gap-1 self-start rounded-xl bg-surface p-1"
          >
            {tab("url", "По ссылке")}
            {tab("file", "Файлом")}
          </div>
          <FormError error={create.error} />
          {mode === "url" ? (
            <Field
              label="Ссылка на календарь"
              hint="Календарь будет обновляться автоматически."
              error={problem}
            >
              <Input
                type="url"
                inputMode="url"
                placeholder="webcal://…"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
              />
            </Field>
          ) : (
            <Field
              label="Файл .ics"
              hint="Файл импортируется один раз."
              error={problem}
            >
              <Input
                type="file"
                accept=".ics,text/calendar"
                className="py-2"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            </Field>
          )}
          <Button
            type="submit"
            className="self-start"
            disabled={create.isPending}
          >
            {create.isPending ? "Загружаем…" : "Импортировать"}
          </Button>
        </CardContent>
      </form>
    </Card>
  );
}
