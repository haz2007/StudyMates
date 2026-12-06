import {
  CalendarClock,
  CalendarX,
  Link2,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useDeleteSource, useSyncSource } from "@/api/schedule";
import type { SourceOut } from "@/api/types";
import { EmptyState, FormError } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatDate, formatDateTime } from "@/lib/format";
import {
  changesSummary,
  pairsLabel,
  SOURCE_KIND_LABELS,
  syncErrorMessage,
  templatePath,
} from "@/lib/schedule";

const KIND_ICONS = {
  template: CalendarClock,
  ics_url: Link2,
  ics_file: Upload,
  manual: CalendarX,
} as const;

function SourceDetails({ source }: { source: SourceOut }) {
  if (source.kind === "template" && source.term_start && source.term_end) {
    return (
      <p className="text-sm text-ink-muted">
        Семестр {formatDate(source.term_start)} — {formatDate(source.term_end)}
        {" · "}
        {pairsLabel(source.entries.length)} в неделю
        {source.breaks.length > 0
          ? ` · перерывов: ${source.breaks.length}`
          : null}
      </p>
    );
  }
  if (source.ics_url) {
    return (
      <p className="truncate text-sm text-ink-muted" title={source.ics_url}>
        {new URL(source.ics_url).host}
      </p>
    );
  }
  return null;
}

function SyncStatus({ source }: { source: SourceOut }) {
  if (source.last_sync_error) {
    return (
      <Alert tone="error">
        {syncErrorMessage(source.last_sync_error)} Показаны занятия из последней
        удачной загрузки.
      </Alert>
    );
  }
  if (!source.last_synced_at) return null;
  const changes = source.last_sync_changes;
  return (
    <p className="text-xs text-ink-muted">
      Обновлено {formatDateTime(source.last_synced_at)}
      {changes ? ` · ${changesSummary(changes)}` : null}
      {changes?.truncated ? " · показаны не все повторы" : null}
    </p>
  );
}

function SourceItem({
  source,
  studentId,
  canManage,
}: {
  source: SourceOut;
  studentId: string | undefined;
  canManage: boolean;
}) {
  const sync = useSyncSource();
  const remove = useDeleteSource();
  const [confirming, setConfirming] = useState(false);
  const Icon = KIND_ICONS[source.kind];

  return (
    <li className="flex flex-col gap-2 rounded-xl border border-ink/10 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Icon aria-hidden="true" className="size-4 text-brand-500" />
        <h3 className="font-bold">{source.name}</h3>
        <Badge>{SOURCE_KIND_LABELS[source.kind]}</Badge>
      </div>
      <SourceDetails source={source} />
      <SyncStatus source={source} />
      <FormError error={sync.error ?? remove.error} />
      {canManage ? (
        <div className="flex flex-wrap gap-2">
          {source.kind === "template" ? (
            <Button asChild variant="outline" size="sm">
              <Link to={templatePath(studentId, source.id)}>Изменить пары</Link>
            </Button>
          ) : null}
          {source.kind === "ics_url" ? (
            <Button
              variant="outline"
              size="sm"
              disabled={sync.isPending}
              onClick={() => sync.mutate(source.id)}
            >
              <RefreshCw aria-hidden="true" />
              {sync.isPending ? "Обновляем…" : "Обновить"}
            </Button>
          ) : null}
          {confirming ? (
            <>
              <Button
                variant="destructive"
                size="sm"
                disabled={remove.isPending}
                onClick={() => remove.mutate(source.id)}
              >
                Да, удалить вместе с занятиями
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setConfirming(false)}
              >
                Отмена
              </Button>
            </>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setConfirming(true)}
            >
              <Trash2 aria-hidden="true" />
              Удалить
            </Button>
          )}
        </div>
      ) : null}
    </li>
  );
}

export function SourcesCard({
  sources,
  studentId,
  canManage,
}: {
  sources: SourceOut[];
  studentId: string | undefined;
  canManage: boolean;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Источники расписания</CardTitle>
        <CardDescription>
          Пары из шаблона и календари по ссылке складываются в общую занятость.
          Календари по ссылке обновляются сами каждые несколько часов.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {sources.length === 0 ? (
          <EmptyState>
            {canManage
              ? "Пока пусто. Добавьте шаблон пар или календарь из вуза."
              : "Расписание ещё не заполнено."}
          </EmptyState>
        ) : (
          <ul className="flex flex-col gap-3">
            {sources.map((source) => (
              <SourceItem
                key={source.id}
                source={source}
                studentId={studentId}
                canManage={canManage}
              />
            ))}
          </ul>
        )}
        {canManage ? (
          <Button asChild className="self-start">
            <Link to={templatePath(studentId)}>
              <CalendarClock aria-hidden="true" />
              Добавить шаблон пар
            </Link>
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}
