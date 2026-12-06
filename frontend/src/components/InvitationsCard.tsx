import { useState } from "react";

import {
  useInvitations,
  useRevokeInvitation,
  useResendInvitation,
} from "@/api/invitations";
import type { InvitationOut } from "@/api/types";
import { CopyLink } from "@/components/CopyLink";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDateTime } from "@/lib/format";
import { formatRubles } from "@/lib/money";
import { permissionsSummary } from "@/lib/permissions";

const STATUS: Record<
  InvitationOut["status"],
  { label: string; tone: "neutral" | "success" | "warning" | "danger" }
> = {
  pending: { label: "ждёт ответа", tone: "warning" },
  accepted: { label: "принято", tone: "success" },
  expired: { label: "истекло", tone: "neutral" },
  revoked: { label: "отменено", tone: "neutral" },
};

function describe(invitation: InvitationOut): string {
  if (invitation.kind === "student" && invitation.student_terms) {
    const { subject, price_kopecks } = invitation.student_terms;
    const who = invitation.student_name ?? "Ученик";
    return `${who} · ${subject}, ${formatRubles(price_kopecks)}`;
  }
  const access = invitation.permissions
    ? permissionsSummary(invitation.permissions).toLowerCase()
    : "";
  return `Родитель для ${invitation.student_name ?? "ученика"} · ${access}`;
}

/** Invitations the user has sent, with a way to cancel the pending ones. */
export function InvitationsCard() {
  const { data, isPending, error, refetch } = useInvitations();
  const revoke = useRevokeInvitation();
  const resend = useResendInvitation();
  const [fresh, setFresh] = useState<{ id: string; url: string }>();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Отправленные приглашения</CardTitle>
      </CardHeader>
      <CardContent>
        <FormError error={revoke.error ?? resend.error} />
        {isPending ? (
          <Loading />
        ) : error ? (
          <QueryError error={error} onRetry={() => void refetch()} />
        ) : data.length === 0 ? (
          <EmptyState>Вы ещё никого не приглашали.</EmptyState>
        ) : (
          <ul className="flex flex-col divide-y divide-ink/5">
            {data.map((invitation) => {
              const status = STATUS[invitation.status];
              return (
                <li
                  key={invitation.id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3 first:pt-0 last:pb-0"
                >
                  <span className="font-semibold">{describe(invitation)}</span>
                  <Badge tone={status.tone}>{status.label}</Badge>
                  <span className="text-xs text-ink-muted">
                    {invitation.status === "pending"
                      ? `действует до ${formatDateTime(invitation.expires_at)}`
                      : invitation.accepted_at
                        ? formatDateTime(invitation.accepted_at)
                        : formatDateTime(invitation.created_at)}
                  </span>
                  {invitation.status === "pending" ||
                  invitation.status === "expired" ? (
                    <span className="ml-auto flex gap-1">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={resend.isPending}
                        onClick={() =>
                          resend.mutate(invitation.id, {
                            onSuccess: (result) =>
                              setFresh({ id: invitation.id, url: result.url }),
                          })
                        }
                      >
                        Отправить ещё раз
                      </Button>
                      {invitation.status === "pending" ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={revoke.isPending}
                          onClick={() => revoke.mutate(invitation.id)}
                        >
                          Отменить
                        </Button>
                      ) : null}
                    </span>
                  ) : null}
                  {fresh?.id === invitation.id ? (
                    <div className="flex basis-full flex-col gap-2 pt-2">
                      <p className="text-sm text-ink-muted">
                        {invitation.email
                          ? "Письмо с новой ссылкой отправлено ещё раз. "
                          : ""}
                        Старая ссылка больше не работает.
                      </p>
                      <CopyLink url={fresh.url} label="Новая ссылка" />
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
