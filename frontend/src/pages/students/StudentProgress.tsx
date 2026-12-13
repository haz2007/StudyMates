import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { api } from "@/api/client";
import { unwrap } from "@/api/errors";
import { useHomework } from "@/api/homework";
import { useLessons } from "@/api/lessons";
import { Loading, QueryError } from "@/components/states";
import { Card, CardTitle } from "@/components/ui/card";
import { lessonPanelSearch } from "@/lib/lessonPanel";
import { lessonWhen, LESSON_STATUS } from "@/lib/lessons";

const DAY = 24 * 60 * 60 * 1000;

export function StudentProgress({
  studentId,
  canViewLessons,
}: {
  studentId: string;
  canViewLessons: boolean;
}) {
  const [params] = useSearchParams();
  const [now] = useState(() => Date.now());
  const [subject, setSubject] = useState("");
  const homework = useHomework(studentId);
  const lessons = useLessons(
    canViewLessons
      ? {
          start: new Date(now - 90 * DAY).toISOString(),
          end: new Date(now).toISOString(),
        }
      : null,
    studentId,
  );
  const topics = useQuery({
    queryKey: ["lesson-study", "open-topics", studentId],
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}/study/open-topics", {
          params: { path: { student_id: studentId } },
        }),
      ),
  });
  const homeworkItems = homework.data ?? [];
  const lessonItems = (lessons.data ?? []).filter(
    (item) => Date.parse(item.ends_at) <= now,
  );
  const topicItems = topics.data ?? [];
  const matches = (item: { subject: string }) =>
    !subject || item.subject === subject;
  const subjects = [
    ...new Set(
      [...homeworkItems, ...lessonItems, ...topicItems].map(
        (item) => item.subject,
      ),
    ),
  ].sort();
  const assignments = homeworkItems.filter(matches);
  const pendingTopics = topicItems.filter(matches);
  const pastLessons = lessonItems.filter(matches);
  const error =
    homework.error ?? topics.error ?? (canViewLessons ? lessons.error : null);

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle>Прогресс</CardTitle>
        {subjects.length > 1 ? (
          <label className="text-sm font-semibold">
            Предмет{" "}
            <select
              className="rounded border border-ink/15 p-1"
              value={subject}
              onChange={(event) => setSubject(event.target.value)}
            >
              <option value="">Все предметы</option>
              {subjects.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        ) : null}
      </div>
      {homework.isPending ||
      topics.isPending ||
      (canViewLessons && lessons.isPending) ? (
        <Loading />
      ) : error ? (
        <QueryError
          error={error}
          onRetry={() => {
            void homework.refetch();
            void topics.refetch();
            if (canViewLessons) void lessons.refetch();
          }}
        />
      ) : (
        <>
          <dl className="flex flex-wrap gap-3">
            <div className="rounded-lg bg-brand-50 p-3">
              <dt>Принято заданий</dt>
              <dd className="font-bold">
                {assignments.filter((item) => item.accepted === true).length} из{" "}
                {assignments.length}
              </dd>
            </div>
            <div className="rounded-lg bg-surface p-3">
              <dt>Тем к разбору</dt>
              <dd className="font-bold">{pendingTopics.length}</dd>
            </div>
            {canViewLessons ? (
              <div className="rounded-lg bg-surface p-3">
                <dt>Пропусков за 90 дней</dt>
                <dd className="font-bold">
                  {
                    pastLessons.filter((item) => item.status === "missed")
                      .length
                  }
                </dd>
              </div>
            ) : null}
          </dl>
          <section className="grid gap-2">
            <h3 className="font-bold">Темы к разбору</h3>
            {pendingTopics.length ? (
              <ul className="divide-y divide-ink/10">
                {pendingTopics.map((topic) => (
                  <li className="grid gap-1 py-2" key={topic.id}>
                    {canViewLessons ? (
                      <Link
                        to={lessonPanelSearch(params, topic.lesson_id)}
                        className="text-sm font-semibold text-brand-600 underline"
                      >
                        {topic.subject} · открыть занятие
                      </Link>
                    ) : (
                      <strong>{topic.subject}</strong>
                    )}
                    <p className="text-sm break-words whitespace-pre-wrap">
                      {topic.text}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-ink-muted">Открытых тем пока нет.</p>
            )}
          </section>
          {pastLessons.length ? (
            <section className="grid gap-2">
              <h3 className="font-bold">Последние занятия</h3>
              <ul className="divide-y divide-ink/10">
                {pastLessons
                  .slice(-5)
                  .reverse()
                  .map((item) => (
                    <li key={item.id} className="py-2 text-sm">
                      <Link
                        to={lessonPanelSearch(params, item.id)}
                        className="font-semibold text-brand-600 underline"
                      >
                        {item.subject}
                      </Link>
                      {" · "}
                      {lessonWhen(item)} · {LESSON_STATUS[item.status].label}
                    </li>
                  ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </Card>
  );
}
