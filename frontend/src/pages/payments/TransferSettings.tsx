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
  if (settings.isPending) return <Loading />;
  if (settings.error)
    return (
      <QueryError
        error={settings.error}
        onRetry={() => void settings.refetch()}
      />
    );
  const url = draft ?? settings.data.url ?? "";
  return (
    <Card>
      <CardTitle>Перевод через банк</CardTitle>
      <form
        className="grid gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(url.trim() || null, {
            onSuccess: () => setDraft(undefined),
          });
        }}
      >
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
        {save.isSuccess && draft === undefined ? (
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
