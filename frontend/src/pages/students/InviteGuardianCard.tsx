import { useState, type FormEvent } from "react";

import { useCreateInvitation } from "@/api/invitations";
import { ALL_PERMISSIONS, type StudentDetail } from "@/api/types";
import { CopyLink } from "@/components/CopyLink";
import { PermissionsFields } from "@/components/PermissionsFields";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { emailError } from "@/lib/validation";

export function InviteGuardianCard({
  student,
  isSelf,
}: {
  student: StudentDetail;
  isSelf: boolean;
}) {
  const create = useCreateInvitation();
  const [permissions, setPermissions] = useState(ALL_PERMISSIONS);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string>();

  function submit(event: FormEvent) {
    event.preventDefault();
    const problem = email.trim() ? emailError(email) : undefined;
    setError(problem);
    if (problem) return;
    create.mutate({
      kind: "guardian",
      student_id: student.id,
      permissions: pickRights ? permissions : ALL_PERMISSIONS,
      email: email.trim() || null,
    });
  }

  const needsConsent = student.guardian_consent_required && !isSelf;
  // A student inviting a parent does not pick rights up front: the parent gets the full
  // view, and an adult student narrows it later with «Права» in the list of parents.
  const pickRights = !isSelf;

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {isSelf ? "Пригласить родителя" : "Пригласить родителя ученика"}
        </CardTitle>
        <CardDescription>
          {needsConsent
            ? "Родитель увидит данные только после согласия ученика."
            : isSelf && student.guardian_consent_required
              ? "Родитель получит доступ, как только примет приглашение. Что ему видно, можно поменять кнопкой «Права» в списке родителей."
              : "Родитель получит доступ сразу после того, как примет приглашение."}
        </CardDescription>
      </CardHeader>
      {create.data ? (
        <CardContent>
          <CopyLink url={create.data.url} label="Ссылка для родителя" />
          <Button
            variant="outline"
            className="self-start"
            onClick={() => {
              create.reset();
              setEmail("");
            }}
          >
            Пригласить ещё
          </Button>
        </CardContent>
      ) : (
        <form onSubmit={submit} noValidate>
          <CardContent>
            <FormError error={create.error} />
            {pickRights ? (
              <PermissionsFields
                value={permissions}
                onChange={setPermissions}
              />
            ) : null}
            <Field
              label="Email родителя"
              hint="Необязательно: пришлём ссылку письмом."
              error={error}
            >
              <Input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
            <Button
              type="submit"
              className="self-start"
              disabled={create.isPending}
            >
              {create.isPending ? "Создаём…" : "Создать приглашение"}
            </Button>
          </CardContent>
        </form>
      )}
    </Card>
  );
}
