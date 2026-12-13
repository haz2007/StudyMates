import { Link } from "react-router";

import { useReviewQueue } from "@/api/homework";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { useReturnState } from "@/features/returnTo";
import { formatDateTime } from "@/lib/format";

export function ReviewQueueCard() {
  const returnState = useReturnState();
  const queue = useReviewQueue(true);
  return (
    <Card>
      <CardTitle>Домашние работы на проверке</CardTitle>
      {queue.isPending ? (
        <Loading />
      ) : queue.error ? (
        <QueryError error={queue.error} onRetry={() => void queue.refetch()} />
      ) : queue.data.length ? (
        <ul className="divide-y divide-ink/10">
          {queue.data.map((item) => (
            <li
              className="flex flex-wrap items-start justify-between gap-3 py-3"
              key={item.id}
            >
              <div className="min-w-0 flex-1">
                <p className="font-semibold">
                  {item.student_name} · {item.subject}
                </p>
                <p className="text-sm text-ink-muted">
                  Сдано {formatDateTime(item.submitted_at)}
                </p>
                <p className="mt-1 line-clamp-2 text-sm break-words">
                  {item.instructions}
                </p>
              </div>
              <Button asChild size="sm" variant="outline">
                <Link
                  state={returnState}
                  to={`/app/students/${item.student_id}?tab=homework&assignment=${item.id}`}
                >
                  Проверить работу
                </Link>
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState>Работ на проверке пока нет.</EmptyState>
      )}
    </Card>
  );
}
