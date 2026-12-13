import { useState } from "react";

import { useSaveTransferSettings, useTransferSettings } from "@/api/payments";
import { FormError, Loading, QueryError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";

export function TransferSettings() {
  const settings = useTransferSettings();
  const save = useSaveTransferSettings();
  const [draft, setDraft] = useState<string>();
  const [draftPhone, setPhone] = useState<string>();
  const [draftBank, setBank] = useState<string>();
  const [phoneError, setPhoneError] = useState<string>();
  if (settings.isPending) return <Loading />;
  if (settings.error)
    return (
      <QueryError
        error={settings.error}
        onRetry={() => void settings.refetch()}
      />
    );
  const url = draft ?? settings.data.url ?? "";
  const phone = draftPhone ?? settings.data.phone ?? "";
  const bank = draftBank ?? settings.data.bank ?? "";
  return (
    <Card>
      <CardTitle>Перевод через банк</CardTitle>
      <form
        className="grid gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const digits = phone.replace(/[^0-9]/g, "");
          const normalized = digits
            ? `+7${digits.replace(/^[78](?=[0-9]{10}$)/, "")}`
            : null;
          if (
            phone.trim() &&
            (!normalized || !/^\+7[0-9]{10}$/.test(normalized))
          ) {
            setPhoneError("Введите российский номер телефона.");
            return;
          }
          setPhoneError(undefined);
          save.mutate(
            {
              url: url.trim() || null,
              phone: normalized,
              bank: bank.trim() || null,
            },
            {
              onSuccess: () => {
                setDraft(undefined);
                setPhone(undefined);
                setBank(undefined);
              },
            },
          );
        }}
      >
        <Field
          label="Телефон для СБП"
          hint="Необязательно, например +7 900 000-00-00."
          error={phoneError}
        >
          <Input
            type="tel"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        </Field>
        <Field
          label="Банк получателя"
          hint="Укажите банк, в который должен поступить перевод."
        >
          <Input
            maxLength={100}
            value={bank}
            onChange={(event) => setBank(event.target.value)}
          />
        </Field>
        <Field
          label="Ссылка на перевод"
          hint="Вставьте HTTPS-ссылку на перевод, которую выдал ваш банк. Её увидят ученики и родители с доступом к оплатам. Чтобы убрать ссылку, очистите поле и сохраните."
        >
          <Input
            type="url"
            maxLength={2048}
            value={url}
            onChange={(event) => setDraft(event.target.value)}
          />
        </Field>
        <FormError error={save.error} />
        {save.isSuccess &&
        draft === undefined &&
        draftPhone === undefined &&
        draftBank === undefined ? (
          <p role="status" className="text-sm text-brand-600">
            Сохранено
          </p>
        ) : null}
        <Button
          type="submit"
          className="justify-self-start"
          disabled={save.isPending}
        >
          Сохранить
        </Button>
      </form>
    </Card>
  );
}
