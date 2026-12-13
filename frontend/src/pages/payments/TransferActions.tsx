import { useState } from "react";

import { useTransferReport, type Charge } from "@/api/payments";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { formatRubles, kopecksToInput, parseRubles } from "@/lib/money";

export function TransferActions({ item }: { item: Charge }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const report = useTransferReport(item.lesson_id);
  const pending = item.pending_report;
  const amount = parseRubles(draft);
  const valid =
    amount !== null && amount > 0 && amount <= item.remaining_kopecks;

  if (pending) {
    return (
      <div className="grid gap-2 rounded-xl bg-surface p-3 text-sm">
        <p>
          <strong>{formatRubles(pending.amount_kopecks)}</strong> · ждёт
          подтверждения репетитора
        </p>
        {item.can_record_payment ? (
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              disabled={report.isPending}
              onClick={() =>
                report.mutate({ report_id: pending.id, approved: true })
              }
            >
              Подтвердить оплату
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={report.isPending}
              onClick={() =>
                report.mutate({ report_id: pending.id, approved: false })
              }
            >
              Отклонить
            </Button>
          </div>
        ) : null}
        <FormError error={report.error} />
      </div>
    );
  }
  if (item.can_record_payment || item.remaining_kopecks <= 0) return null;

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap gap-2">
        {item.payment_url ? (
          <Button asChild size="sm">
            <a
              href={item.payment_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Открыть ссылку банка
            </a>
          </Button>
        ) : (
          <p className="basis-full text-sm text-ink-muted">
            Ссылку для перевода можно уточнить у репетитора.
          </p>
        )}
        <Button
          type="button"
          size="sm"
          variant="outline"
          aria-expanded={open}
          onClick={() => {
            if (!open) setDraft(kopecksToInput(item.remaining_kopecks));
            setOpen(!open);
          }}
        >
          Я оплатил
        </Button>
      </div>
      {open ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (valid)
              report.mutate(
                { amount_kopecks: amount },
                { onSuccess: () => setOpen(false) },
              );
          }}
        >
          <Field label="Перевёл, ₽">
            <Input
              required
              inputMode="decimal"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
            />
          </Field>
          <Button type="submit" size="sm" disabled={!valid || report.isPending}>
            Отправить на подтверждение
          </Button>
          <FormError error={report.error} />
        </form>
      ) : null}
    </div>
  );
}
