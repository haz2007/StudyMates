import { useState } from "react";
import { Link } from "react-router";

import { useAddCharge, useCharges } from "@/api/payments";
import type { LessonOut } from "@/api/types";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { formatRubles } from "@/lib/money";

export function LessonChargeAction({ lesson }: { lesson: LessonOut }) {
  const [open, setOpen] = useState(false);
  const [due, setDue] = useState("");
  const add = useAddCharge(lesson.id);
  const charges = useCharges();

  if (
    add.isSuccess ||
    charges.data?.some((charge) => charge.lesson_id === lesson.id)
  ) {
    return (
      <Link
        className="self-start text-sm font-semibold text-brand-600 underline"
        to="/app/payments"
      >
        Открыть оплаты
      </Link>
    );
  }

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
