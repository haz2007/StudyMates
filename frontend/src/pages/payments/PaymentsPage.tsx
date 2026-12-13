import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { useCharges, useRecordPayment, type Charge } from "@/api/payments";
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
import { Input } from "@/components/ui/input";
import { formatDay } from "@/lib/lessons";
import { formatRubles, kopecksToInput, parseRubles } from "@/lib/money";

import { TransferActions } from "./TransferActions";

export function PaymentsDisclosure({
  initiallyOpen,
}: {
  initiallyOpen: boolean;
}) {
  const panel = useRef<HTMLDetailsElement>(null);
  const [open, setOpen] = useState(initiallyOpen);
  const charges = useCharges();
  const outstanding = (charges.data ?? []).reduce(
    (total, item) => total + item.remaining_kopecks,
    0,
  );

  useEffect(() => {
    if (initiallyOpen) panel.current?.querySelector("summary")?.focus();
  }, [initiallyOpen]);

  return (
    <details
      ref={panel}
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
      className="scroll-mt-32 rounded-2xl border border-ink/10 bg-white"
    >
      <summary className="cursor-pointer rounded-2xl px-4 py-4 font-bold sm:px-6">
        Оплаты
        {outstanding > 0 ? (
          <span className="ml-3 text-sm text-brand-600">
            {formatRubles(outstanding)} к оплате
          </span>
        ) : null}
      </summary>
      {open ? (
        <div className="border-t border-ink/10 p-3 sm:p-4">
          <PaymentsCard embedded />
        </div>
      ) : null}
    </details>
  );
}

export function PaymentsCard({
  studentId,
  embedded = false,
}: {
  studentId?: string;
  embedded?: boolean;
}) {
  const charges = useCharges(studentId);
  const [params] = useSearchParams();
  if (charges.isPending) return <Loading />;
  if (charges.error)
    return (
      <QueryError
        error={charges.error}
        onRetry={() => void charges.refetch()}
      />
    );
  const amount = charges.data.reduce(
    (sum, item) => sum + item.remaining_kopecks,
    0,
  );
  return (
    <Card className={embedded ? "border-0 p-0 shadow-none sm:p-0" : undefined}>
      <CardTitle>
        {amount
          ? `К оплате · ${formatRubles(amount)}`
          : "Неоплаченных начислений нет"}
      </CardTitle>
      {charges.data.length ? (
        <ul className="divide-y divide-ink/10">
          {charges.data.map((item) => (
            <PaymentRow
              key={item.lesson_id}
              item={item}
              highlighted={params.get("charge") === item.lesson_id}
            />
          ))}
        </ul>
      ) : (
        <EmptyState>
          Начисления появятся после того, как репетитор отметит их в истории
          занятий.
        </EmptyState>
      )}
      {!studentId && !embedded ? (
        <Button asChild size="sm" variant="outline" className="self-start">
          <Link to="/app/lessons?tab=history">История занятий</Link>
        </Button>
      ) : null}
    </Card>
  );
}

export function PaymentRow({
  item,
  highlighted = false,
}: {
  item: Charge;
  highlighted?: boolean;
}) {
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (highlighted) row.current?.focus();
  }, [highlighted]);
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [paymentId, setPaymentId] = useState("");
  const payment = useRecordPayment(item.lesson_id);
  const kopecks = parseRubles(amount);
  const valid =
    kopecks !== null && kopecks > 0 && kopecks <= item.remaining_kopecks;
  const status =
    item.remaining_kopecks === 0
      ? "Оплачено"
      : item.overdue
        ? "Просрочено"
        : "Ожидает оплаты";

  return (
    <li
      ref={row}
      tabIndex={highlighted ? -1 : undefined}
      className="grid scroll-mt-32 gap-2 py-4 first:pt-0 last:pb-0"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">
          {item.subject} ·{" "}
          {item.can_record_payment ? item.student_name : item.tutor_name}
        </p>
        <Badge
          tone={
            item.overdue
              ? "danger"
              : item.remaining_kopecks
                ? "neutral"
                : "success"
          }
        >
          {status}
        </Badge>
      </div>
      <p className="text-sm text-ink-muted first-letter:uppercase">
        {formatDay(new Date(item.starts_at))} ·{" "}
        {formatRubles(item.amount_kopecks)}
        {item.paid_kopecks
          ? ` · получено ${formatRubles(item.paid_kopecks)}`
          : ""}
        {item.due_on
          ? ` · срок ${formatDay(new Date(`${item.due_on}T12:00:00`))}`
          : ""}
      </p>
      <TransferActions item={item} />
      {item.can_record_payment &&
      item.remaining_kopecks > 0 &&
      !item.pending_report ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="justify-self-start"
          aria-expanded={open}
          onClick={() => {
            if (!open) {
              setAmount(kopecksToInput(item.remaining_kopecks));
              setPaymentId(crypto.randomUUID());
              payment.reset();
            }
            setOpen(!open);
          }}
        >
          Записать оплату
        </Button>
      ) : null}
      {open && item.remaining_kopecks > 0 && !item.pending_report ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (valid)
              payment.mutate(
                { id: paymentId, amount_kopecks: kopecks },
                { onSuccess: () => setOpen(false) },
              );
          }}
        >
          <Field label="Получено, ₽">
            <Input
              inputMode="decimal"
              value={amount}
              onChange={(event) => {
                setAmount(event.target.value);
                setPaymentId(crypto.randomUUID());
              }}
            />
          </Field>
          <Button
            type="submit"
            size="sm"
            disabled={!valid || payment.isPending}
          >
            Сохранить
          </Button>
          <FormError error={payment.error} />
        </form>
      ) : null}
    </li>
  );
}
