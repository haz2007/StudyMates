import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  useAddBlock,
  useBusy,
  useDeleteBlock,
  type CalendarOwner,
} from "@/api/schedule";
import type { BusyBlockOut } from "@/api/types";
import { EmptyState, FormError, Loading } from "@/components/states";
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
import { formatDateTime } from "@/lib/format";

const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;
/** How far ahead the list of blocks looks: the backend keeps a block at most this long. */
const LOOK_AHEAD_DAYS = 92;

const pad = (value: number) => String(value).padStart(2, "0");

/** A Date → "2026-12-07T15:00" for <input type="datetime-local">, in local time. */
function localInput(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function nextHour(): Date {
  const date = new Date(Date.now() + HOUR);
  date.setMinutes(0, 0, 0);
  return date;
}

function span(block: BusyBlockOut): string {
  const start = new Date(block.starts_at);
  const end = new Date(block.ends_at);
  const sameDay = start.toDateString() === end.toDateString();
  const endText = sameDay
    ? `${pad(end.getHours())}:${pad(end.getMinutes())}`
    : formatDateTime(block.ends_at);
  return `${formatDateTime(block.starts_at)} — ${endText}`;
}

/**
 * Busy time typed in by hand: a doctor's appointment, a trip, a holiday. Not everyone
 * has a calendar link, and some time is closed just once: a block closes it for lessons.
 */
export function ManualBlocksCard({
  studentId,
  sourceId,
  picked,
}: {
  studentId: CalendarOwner;
  /** Time picked in the calendar: the form starts with it and gets the focus. */
  picked?: { start: Date; end: Date };
  /** The calendar's hand-made source, once the first block exists. */
  sourceId: string | undefined;
}) {
  const [range] = useState(() => ({
    start: new Date().toISOString(),
    end: new Date(Date.now() + LOOK_AHEAD_DAYS * DAY).toISOString(),
  }));
  const busy = useBusy(studentId, sourceId ? range : null);
  const add = useAddBlock(studentId);
  const remove = useDeleteBlock();

  const [title, setTitle] = useState("");
  const [startsAt, setStartsAt] = useState(() =>
    localInput(picked?.start ?? nextHour()),
  );
  const [endsAt, setEndsAt] = useState(() =>
    localInput(picked?.end ?? new Date(nextHour().getTime() + 2 * HOUR)),
  );
  const titleInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (picked) titleInput.current?.focus();
  }, [picked]);
  const [error, setError] = useState<string>();

  const blocks = (busy.data ?? []).filter(
    (block) => block.source_id === sourceId,
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    const start = new Date(startsAt);
    const end = new Date(endsAt);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
      setError("Укажите начало и конец.");
      return;
    }
    if (end <= start) {
      setError("Конец должен быть позже начала.");
      return;
    }
    setError(undefined);
    add.mutate(
      {
        title: title.trim(),
        starts_at: start.toISOString(),
        ends_at: end.toISOString(),
      },
      { onSuccess: () => setTitle("") },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Разовые дела</CardTitle>
        <CardDescription>
          Закройте время, когда вы заняты: к врачу, поездка, каникулы. Занятия
          на это время не попадут. Время можно выделить прямо в календаре.
          Повторяющиеся пары удобнее ввести шаблоном на вкладке «Источники».
        </CardDescription>
      </CardHeader>
      <form onSubmit={submit} noValidate>
        <CardContent>
          <FormError error={add.error} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Field label="Что за дело" hint="Можно не писать">
              <Input
                ref={titleInput}
                maxLength={200}
                placeholder="Занят"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </Field>
            <Field label="С" error={error}>
              <Input
                type="datetime-local"
                value={startsAt}
                onChange={(event) => setStartsAt(event.target.value)}
              />
            </Field>
            <Field label="До">
              <Input
                type="datetime-local"
                value={endsAt}
                onChange={(event) => setEndsAt(event.target.value)}
              />
            </Field>
          </div>
          <Button type="submit" className="self-start" disabled={add.isPending}>
            {add.isPending ? "Закрываем…" : "Закрыть это время"}
          </Button>
        </CardContent>
      </form>
      <FormError error={remove.error} />
      {!sourceId ? null : busy.isPending ? (
        <Loading />
      ) : blocks.length === 0 ? (
        <EmptyState>Впереди разовых дел нет.</EmptyState>
      ) : (
        <ul
          aria-label="Разовые дела впереди"
          className="flex flex-col divide-y divide-ink/5"
        >
          {blocks.map((block) => (
            <li
              key={block.id}
              className="flex items-center gap-3 py-3 first:pt-0 last:pb-0"
            >
              <span className="flex flex-1 flex-col">
                <span className="font-bold">{block.title}</span>
                <span className="text-sm text-ink-muted">{span(block)}</span>
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Убрать «${block.title}»`}
                title="Убрать"
                disabled={remove.isPending}
                onClick={() => remove.mutate(block.id)}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
