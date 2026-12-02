import { useState } from "react";

import {
  useConsent,
  useRevokeGuardianLink,
  useUpdateGuardianLink,
} from "@/api/students";
import type { GuardianOut, StudentDetail } from "@/api/types";
import { PermissionsFields } from "@/components/PermissionsFields";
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
import { useCurrentUser } from "@/features/currentUser";
import { allows, permissionsSummary } from "@/lib/permissions";

type Props = { student: StudentDetail; isSelf: boolean };

export function GuardiansCard({ student, isSelf }: Props) {
  const canManage = allows(student.allowed_actions, "student.manage_guardians");
  const minorWithAccount =
    isSelf && student.has_account && !student.guardian_consent_required;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Родители</CardTitle>
        <CardDescription>
          {!student.guardian_consent_required
            ? "Родители видят то, что отмечено в их правах доступа."
            : isSelf
              ? "Родитель видит ваши данные только с вашего согласия и только то, что вы разрешили."
              : "Родитель видит данные ученика только с его согласия и только то, что разрешено."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {minorWithAccount ? (
          <Alert>Пока вам нет 18, доступ родителей настраивают они сами.</Alert>
        ) : null}
        {student.guardians.length === 0 ? (
          <EmptyState>Родители не подключены.</EmptyState>
        ) : (
          <ul className="flex flex-col divide-y divide-ink/5">
            {student.guardians.map((guardian) => (
              <GuardianRow
                key={guardian.link_id}
                guardian={guardian}
                isSelf={isSelf}
                canManage={canManage}
              />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function GuardianRow({
  guardian,
  isSelf,
  canManage,
}: {
  guardian: GuardianOut;
  isSelf: boolean;
  canManage: boolean;
}) {
  const me = useCurrentUser();
  const consent = useConsent();
  const revoke = useRevokeGuardianLink();
  const [editing, setEditing] = useState(false);

  const isMe = guardian.guardian_id === me.id;
  const pending = guardian.consent_status === "pending";
  const canEdit = canManage && !isMe;
  const canRevoke = canManage || isMe;

  function revokeAccess() {
    const question = isMe
      ? "Отказаться от доступа к профилю ученика?"
      : `Отозвать доступ у ${guardian.guardian_name}?`;
    if (window.confirm(question)) revoke.mutate(guardian.link_id);
  }

  return (
    <li className="flex flex-col gap-3 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="font-bold">
          {guardian.guardian_name}
          {isMe ? " (вы)" : ""}
        </span>
        {pending ? <Badge tone="warning">ждёт согласия</Badge> : null}
        <span className="text-sm text-ink-muted">
          {permissionsSummary(guardian.permissions)}
        </span>
        <div className="ml-auto flex flex-wrap gap-1">
          {isSelf && pending ? (
            <Button
              size="sm"
              disabled={consent.isPending}
              onClick={() => consent.mutate(guardian.link_id)}
            >
              Разрешить доступ
            </Button>
          ) : null}
          {canEdit && !editing ? (
            <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
              Права
            </Button>
          ) : null}
          {canRevoke ? (
            <Button
              variant="ghost"
              size="sm"
              disabled={revoke.isPending}
              onClick={revokeAccess}
            >
              {isMe
                ? "Отказаться"
                : pending && isSelf
                  ? "Отклонить"
                  : "Отозвать"}
            </Button>
          ) : null}
        </div>
      </div>
      <FormError error={consent.error ?? revoke.error} />
      {editing ? (
        <EditPermissions guardian={guardian} onDone={() => setEditing(false)} />
      ) : null}
    </li>
  );
}

function EditPermissions({
  guardian,
  onDone,
}: {
  guardian: GuardianOut;
  onDone: () => void;
}) {
  const update = useUpdateGuardianLink();
  const [permissions, setPermissions] = useState(guardian.permissions);

  return (
    <div className="flex flex-col gap-3 rounded-xl bg-surface p-4">
      <FormError error={update.error} />
      <PermissionsFields
        value={permissions}
        onChange={setPermissions}
        disabled={update.isPending}
        legend={`Что видит ${guardian.guardian_name}`}
      />
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={update.isPending}
          onClick={() =>
            update.mutate(
              { linkId: guardian.link_id, permissions },
              { onSuccess: onDone },
            )
          }
        >
          Сохранить
        </Button>
        <Button variant="ghost" size="sm" onClick={onDone}>
          Отмена
        </Button>
      </div>
    </div>
  );
}
