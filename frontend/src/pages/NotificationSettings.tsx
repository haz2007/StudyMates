import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { unwrap } from "@/api/errors";
import type { components } from "@/api/schema";
import { FormError, Loading, QueryError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";

type Channel = components["schemas"]["PreferencesIn"]["channel"];

const key = ["notification-preferences"];

export function NotificationSettings({ email }: { email: string }) {
  const cache = useQueryClient();
  const [link, setLink] = useState<string>();
  const settings = useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET("/api/notifications/preferences")),
    refetchInterval: (query) =>
      link && !query.state.data?.telegram_connected ? 2500 : false,
  });
  const save = useMutation({
    mutationFn: (channel: Channel) =>
      unwrap(api.PUT("/api/notifications/preferences", { body: { channel } })),
    onSuccess: (value) => cache.setQueryData(key, value),
  });
  const connect = useMutation({
    mutationFn: () => unwrap(api.POST("/api/notifications/telegram/link")),
    onSuccess: (result) => setLink(result.url),
  });
  const disconnect = useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/notifications/telegram/link")),
    onSuccess: (value) => {
      setLink(undefined);
      cache.setQueryData(key, value);
    },
  });
  const busy = save.isPending || connect.isPending || disconnect.isPending;

  if (settings.isPending) return <Loading />;
  if (settings.error)
    return (
      <QueryError
        error={settings.error}
        onRetry={() => void settings.refetch()}
      />
    );
  const {
    channel,
    telegram_available: available,
    telegram_connected: connected,
  } = settings.data;
  const options = [
    { id: "email", label: "Почта", description: email, disabled: false },
    {
      id: "telegram",
      label: "Telegram",
      description: !available
        ? "Бот пока не подключён к StudyMates"
        : connected
          ? "Аккаунт привязан"
          : "Сначала привяжите аккаунт",
      disabled: !available || !connected,
    },
    {
      id: "off",
      label: "Выключено",
      description: "Обновления видны в кабинете",
      disabled: false,
    },
  ] satisfies {
    id: Channel;
    label: string;
    description: string;
    disabled: boolean;
  }[];

  return (
    <Card>
      <CardTitle>Уведомления</CardTitle>
      <p className="text-sm text-ink-muted">
        Выберите, куда получать обновления по занятиям, домашним заданиям и
        оплатам.
      </p>
      <div
        role="group"
        aria-label="Канал уведомлений"
        className="grid gap-2 sm:grid-cols-3"
      >
        {options.map((option) => (
          <Button
            key={option.id}
            type="button"
            variant={channel === option.id ? "default" : "outline"}
            className="h-auto min-h-16 flex-col items-start gap-1 px-3 py-2 text-left whitespace-normal"
            aria-pressed={channel === option.id}
            disabled={busy || option.disabled}
            onClick={() => {
              if (channel !== option.id) save.mutate(option.id);
            }}
          >
            {option.label}
            <span className="text-xs font-normal break-all">
              {option.description}
            </span>
          </Button>
        ))}
      </div>
      {available ? (
        <div className="flex flex-wrap gap-2">
          {connected ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => disconnect.mutate()}
            >
              Отвязать Telegram
            </Button>
          ) : link ? (
            <>
              <Button asChild size="sm">
                <a href={link} target="_blank" rel="noopener noreferrer">
                  Открыть бота
                </a>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => connect.mutate()}
              >
                Обновить ссылку
              </Button>
              <p className="basis-full text-sm text-ink-muted">
                Нажмите «Старт» в боте. После привязки выберите Telegram выше.
              </p>
            </>
          ) : (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => connect.mutate()}
            >
              Привязать Telegram
            </Button>
          )}
        </div>
      ) : null}
      <FormError error={save.error ?? connect.error ?? disconnect.error} />
    </Card>
  );
}
