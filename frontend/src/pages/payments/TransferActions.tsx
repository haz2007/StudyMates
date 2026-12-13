import { useState } from "react";

import { useTransferReport, type Charge } from "@/api/payments";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { formatRubles, kopecksToInput, parseRubles } from "@/lib/money";

const MAX_FILE_SIZE = 5 * 1024 * 1024;
const TYPES = ["image/png", "image/jpeg", "image/webp"];

export function TransferActions({ item }: { item: Charge }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [screenshot, setScreenshot] = useState<File>();
  const [fileError, setFileError] = useState<string>();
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
        {pending.has_screenshot ? (
          <a
            className="justify-self-start font-semibold text-brand-600 underline"
            href={`/api/payments/charges/${item.lesson_id}/reports/${pending.id}/screenshot`}
          >
            Скачать скриншот оплаты
          </a>
        ) : null}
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
      {item.payment_phone ? (
        <SbpDetails phone={item.payment_phone} bank={item.payment_bank} />
      ) : null}
      <div className="flex flex-wrap gap-2">
        {item.payment_url ? (
          <Button asChild size="sm">
            <a
              href={item.payment_url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Перейти к оплате через СБП
            </a>
          </Button>
        ) : !item.payment_phone ? (
          <p className="basis-full text-sm text-ink-muted">
            Ссылку для перевода можно уточнить у репетитора.
          </p>
        ) : null}
        <Button
          type="button"
          size="sm"
          variant="outline"
          aria-expanded={open}
          onClick={() => {
            if (!open) setDraft(kopecksToInput(item.remaining_kopecks));
            setScreenshot(undefined);
            setFileError(undefined);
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
            if (valid && !fileError)
              report.mutate(
                { amount_kopecks: amount, screenshot },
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
          <Field
            label="Скриншот оплаты"
            hint="Необязательно. PNG, JPG или WebP до 5 МБ."
            error={fileError}
          >
            <Input
              type="file"
              accept={TYPES.join(",")}
              onChange={(event) => {
                const file = event.target.files?.[0];
                const error =
                  file &&
                  (file.size === 0 ||
                    file.size > MAX_FILE_SIZE ||
                    !TYPES.includes(file.type))
                    ? "Выберите PNG, JPG или WebP до 5 МБ."
                    : undefined;
                setScreenshot(error ? undefined : file);
                setFileError(error);
              }}
            />
          </Field>
          <Button
            type="submit"
            size="sm"
            disabled={!valid || Boolean(fileError) || report.isPending}
          >
            Отправить на подтверждение
          </Button>
          <FormError error={report.error} />
        </form>
      ) : null}
    </div>
  );
}

function SbpDetails({ phone, bank }: { phone: string; bank: string | null }) {
  const [status, setStatus] = useState("");
  return (
    <div className="grid gap-1 rounded-xl bg-surface p-3 text-sm">
      <strong>Перевод по номеру через СБП</strong>
      <p className="select-all tabular-nums">
        {phone}
        {bank ? ` · ${bank}` : ""}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          type="button"
          variant="outline"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(phone);
              setStatus("Номер скопирован");
            } catch {
              setStatus("Скопируйте номер из строки выше.");
            }
          }}
        >
          Скопировать номер
        </Button>
        <span role="status">{status}</span>
      </div>
    </div>
  );
}
