import { useState } from "react";

import { useAddCharge, useCharges } from "@/api/payments";
import type { LessonOut } from "@/api/types";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PaymentRow } from "@/pages/payments/PaymentsPage";
import { formatRubles } from "@/lib/money";

export function LessonChargeAction({ lesson }: { lesson: LessonOut }) {
  const [open, setOpen] = useState(false);
  const [due, setDue] = useState("");
  const add = useAddCharge(lesson.id);
  const charges = useCharges();

  const charge = charges.data?.find((item) => item.lesson_id === lesson.id);
  if (charge) {
    return (
      <details className="rounded-lg border border-ink/10 px-3 py-2">
        <summary className="cursor-pointer text-sm font-semibold">
          {charge.remaining_kopecks
            ? `Остаток к оплате · ${formatRubles(charge.remaining_kopecks)}`
            : "Оплачено"}
        </summary>
        <ul className="mt-2 border-t border-ink/10">
          <PaymentRow item={charge} />
        </ul>
      </details>
    );
  }
  if (add.isSuccess)
    return (
      <p className="text-sm font-semibold text-brand-600">
        Начисление сохранено
      </p>
    );

  return (
    <div className="grid gap-2">
      <Button
        variant="outline"
        type="button"
        className="justify-self-start"
        size="sm"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        Начислить оплату
      </Button>
      {open ? (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            add.mutate(due || null);
          }}
        >
          <Field label="Оплатить до" hint="Необязательно">
            <Input
              type="date"
              value={due}
              onChange={(event) => setDue(event.target.value)}
            />
          </Field>
          <Button type="submit" size="sm" disabled={add.isPending}>
            Начислить {formatRubles(lesson.price_kopecks)}
          </Button>
          <FormError error={add.error} />
        </form>
      ) : null}
    </div>
  );
}
