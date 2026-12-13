import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useBusy } from "@/api/schedule";
import type { LessonOut } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { useCurrentUser } from "@/features/currentUser";
import { formatDay, formatTime } from "@/lib/lessons";
import { lessonPanelSearch } from "@/lib/lessonPanel";
import { cn } from "@/lib/utils";

export function DashboardWeek({ lessons }: { lessons: LessonOut[] }) {
  const { id } = useCurrentUser();
  const [search] = useSearchParams();
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number>();
  const [today] = useState(() => new Date());
  const start = new Date(today);
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - ((start.getDay() + 6) % 7) + offset * 7);
  const days = Array.from({ length: 8 }, (_, index) => {
    const day = new Date(start);
    day.setDate(day.getDate() + index);
    return day;
  });
  const busy = useBusy(undefined, {
    start: start.toISOString(),
    end: days[7]!.toISOString(),
  });
  const events = [
    ...(busy.data ?? []).map((block) => ({
      ...block,
      key: `busy:${block.id}`,
      label: block.title || "Занято",
      lesson: false,
    })),
    ...lessons.map((lesson) => ({
      ...lesson,
      key: `lesson:${lesson.id}`,
      label: `${lesson.subject} · ${lesson.tutor_id === id ? lesson.student_name : lesson.tutor_name}`,
      lesson: true,
    })),
  ].sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));

  return (
    <Card className="min-w-0 self-start p-3 sm:p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <CardTitle>Общая неделя</CardTitle>
          <p className="mt-1 text-sm text-ink-muted">
            {formatDay(start)} — {formatDay(days[6]!)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            aria-label="Предыдущая неделя"
            disabled={offset === 0}
            onClick={() => {
              setOffset(0);
              setSelected(undefined);
            }}
          >
            ←
          </Button>
          <Button
            size="sm"
            variant="outline"
            aria-label="Следующая неделя"
            disabled={offset === 1}
            onClick={() => {
              setOffset(1);
              setSelected(undefined);
            }}
          >
            →
          </Button>
          <Button asChild size="sm" variant="outline">
            <Link to="/app/schedule">Полное расписание</Link>
          </Button>
        </div>
      </div>
      <p className="text-xs text-ink-muted">
        <span className="mr-3 font-semibold text-brand-600">Занятия</span>
        <span className="rounded bg-[#ebe8f3] px-1.5 py-0.5">
          Пары и личная занятость
        </span>
      </p>
      {busy.isPending ? (
        <p role="status" className="text-sm text-ink-muted">
          Загружаем занятость…
        </p>
      ) : null}
      {busy.isError ? (
        <p role="status" className="text-sm text-ink-muted">
          Не удалось загрузить личную занятость.
        </p>
      ) : null}
      <div className="overflow-x-auto pb-2">
        <div className="grid min-w-[35rem] grid-cols-7 gap-1.5">
          {days.slice(0, 7).map((day, index) => {
            const next = days[index + 1]!;
            const entries = events.filter(
              (event) =>
                Date.parse(event.starts_at) < next.getTime() &&
                Date.parse(event.ends_at) > day.getTime(),
            );
            const open = selected === index;
            return (
              <section
                key={day.toISOString()}
                className={cn(
                  "min-w-0 rounded-xl border border-ink/10 bg-surface/60 p-2.5",
                  day.toDateString() === today.toDateString() &&
                    "border-brand-300 bg-brand-50",
                )}
              >
                <h3 className="mb-2 text-sm font-bold first-letter:uppercase">
                  {formatDay(day)}
                </h3>
                <ul className="space-y-1.5">
                  {(open ? entries : entries.slice(0, 3)).map((event) => (
                    <li
                      key={event.key}
                      className={cn(
                        "rounded-md px-2 py-1 text-xs break-words",
                        event.lesson
                          ? "bg-brand-50 text-brand-600 ring-1 ring-brand-300/50"
                          : "bg-[#ebe8f3] text-ink-muted",
                      )}
                    >
                      <span className="block font-semibold tabular-nums">
                        {formatTime(
                          new Date(
                            Math.max(
                              day.getTime(),
                              Date.parse(event.starts_at),
                            ),
                          ),
                        )}
                      </span>
                      {event.lesson ? (
                        <Link
                          className="underline decoration-brand-300 hover:decoration-brand-600"
                          to={lessonPanelSearch(search, event.id)}
                        >
                          {event.label}
                        </Link>
                      ) : (
                        event.label
                      )}
                    </li>
                  ))}
                </ul>
                {entries.length > 3 ? (
                  <button
                    type="button"
                    aria-expanded={open}
                    className="mt-2 text-xs font-semibold text-brand-600 underline"
                    onClick={() => setSelected(open ? undefined : index)}
                  >
                    {open ? "Свернуть" : `Ещё ${entries.length - 3}`}
                  </button>
                ) : null}
                {entries.length === 0 ? (
                  <p className="text-xs text-ink-muted">—</p>
                ) : null}
              </section>
            );
          })}
        </div>
      </div>
    </Card>
  );
}
