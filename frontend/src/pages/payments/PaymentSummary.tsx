import { Link } from "react-router";

import { useCharges } from "@/api/payments";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { formatRubles } from "@/lib/money";

export function PaymentSummary() {
  const { data } = useCharges();
  const students = new Map<
    string,
    { name: string; amount: number; overdue: boolean }
  >();
  for (const charge of data ?? []) {
    if (!charge.can_record_payment || !charge.remaining_kopecks) continue;
    const previous = students.get(charge.student_id);
    students.set(charge.student_id, {
      name: charge.student_name,
      amount: (previous?.amount ?? 0) + charge.remaining_kopecks,
      overdue: Boolean(previous?.overdue || charge.overdue),
    });
  }
  if (!students.size) return null;
  const balances = [...students.entries()].sort(
    ([, a], [, b]) =>
      Number(b.overdue) - Number(a.overdue) || b.amount - a.amount,
  );
  const total = balances.reduce((sum, [, student]) => sum + student.amount, 0);
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>К оплате · {formatRubles(total)}</CardTitle>
        <Button asChild size="sm" variant="outline">
          <Link to="/app/lessons?section=payments">Раскрыть оплаты</Link>
        </Button>
      </div>
      <ul className="divide-y divide-ink/10">
        {balances.slice(0, 3).map(([id, student]) => (
          <li
            key={id}
            className="flex flex-wrap justify-between gap-2 py-2 text-sm"
          >
            <span>
              {student.name}
              {student.overdue ? (
                <span className="ml-2 font-semibold text-red-700">
                  Есть просрочка
                </span>
              ) : null}
            </span>
            <strong className="tabular-nums">
              {formatRubles(student.amount)}
            </strong>
          </li>
        ))}
      </ul>
    </Card>
  );
}
