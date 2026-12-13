import { Link } from "react-router";

import { useChildrenCharges } from "@/api/payments";
import { useChildren } from "@/api/students";
import { EmptyState, Loading, QueryError } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { useReturnState } from "@/features/returnTo";
import { formatDay } from "@/lib/lessons";
import { formatRubles } from "@/lib/money";

export function ParentPaymentSummary() {
  const returnState = useReturnState();
  const children = useChildren();
  const visible = (children.data ?? []).filter((child) =>
    child.student?.allowed_actions.includes("student.finance"),
  );
  const queries = useChildrenCharges(visible.map((child) => child.student_id));
  const failed = queries.find((query) => query.isError);
  const balance = (index: number) =>
    (queries[index]?.data ?? []).filter(
      (charge) => charge.remaining_kopecks > 0,
    );
  const total = visible.reduce(
    (sum, _, index) =>
      sum +
      balance(index).reduce(
        (amount, charge) => amount + charge.remaining_kopecks,
        0,
      ),
    0,
  );

  return (
    <Card>
      <CardTitle>К оплате за занятия</CardTitle>
      {children.error ? (
        <QueryError
          error={children.error}
          onRetry={() => void children.refetch()}
        />
      ) : failed ? (
        <QueryError
          error={failed.error}
          onRetry={() => {
            for (const query of queries)
              if (query.isError) void query.refetch();
          }}
        />
      ) : children.isPending || queries.some((query) => query.isPending) ? (
        <Loading />
      ) : !visible.length ? (
        <EmptyState>
          Начисления появятся, когда у вас будет доступ к оплатам ребёнка.
        </EmptyState>
      ) : (
        <>
          <p className="text-2xl font-extrabold tabular-nums">
            {formatRubles(total)}
          </p>
          <div className="grid gap-3 lg:grid-cols-2">
            {visible.map((child, index) => {
              const charges = balance(index);
              const href = `/app/students/${child.student_id}?tab=payments`;
              return (
                <section
                  key={child.student_id}
                  className="grid gap-2 rounded-xl border border-ink/10 p-3"
                >
                  <div className="flex flex-wrap justify-between gap-2">
                    <h3 className="font-bold">{child.full_name}</h3>
                    <Link
                      to={href}
                      state={returnState}
                      className="text-sm font-semibold text-brand-600 underline"
                    >
                      Все оплаты
                    </Link>
                  </div>
                  {charges.length ? (
                    <ul className="divide-y divide-ink/10">
                      {charges.map((charge) => (
                        <li
                          key={charge.lesson_id}
                          className="grid gap-1 py-2 text-sm"
                        >
                          <div className="flex flex-wrap justify-between gap-2">
                            <Link
                              to={`${href}&charge=${charge.lesson_id}`}
                              state={returnState}
                              className="font-semibold text-brand-600 underline"
                            >
                              {charge.subject} · {charge.tutor_name}
                            </Link>
                            <strong className="tabular-nums">
                              {formatRubles(charge.remaining_kopecks)}
                            </strong>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            {charge.overdue ? (
                              <Badge tone="danger">Просрочено</Badge>
                            ) : null}
                            {charge.pending_report ? (
                              <Badge tone="warning">
                                {formatRubles(
                                  charge.pending_report.amount_kopecks,
                                )}{" "}
                                ждёт подтверждения
                              </Badge>
                            ) : null}
                            {charge.due_on ? (
                              <span className="text-ink-muted">
                                Срок{" "}
                                {formatDay(
                                  new Date(`${charge.due_on}T12:00:00`),
                                )}
                              </span>
                            ) : null}
                          </div>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-ink-muted">
                      Неоплаченных занятий нет.
                    </p>
                  )}
                </section>
              );
            })}
          </div>
        </>
      )}
    </Card>
  );
}
