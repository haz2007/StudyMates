import { LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { errorMessage } from "@/api/errors";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

export function Loading({ label = "Загружаем…" }: { label?: string }) {
  return (
    <p
      role="status"
      className="flex items-center justify-center gap-2 py-10 text-sm text-ink-muted"
    >
      <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
      {label}
    </p>
  );
}

export function QueryError({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  return (
    <Alert tone="error" className="flex items-center justify-between gap-3">
      <span>{errorMessage(error)}</span>
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>
          Повторить
        </Button>
      ) : null}
    </Alert>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-xl border border-dashed border-ink/15 px-4 py-6 text-center text-sm text-ink-muted">
      {children}
    </p>
  );
}

/** A form-level error from a failed mutation. */
export function FormError({ error }: { error: unknown }) {
  if (!error) return null;
  return <Alert tone="error">{errorMessage(error)}</Alert>;
}
