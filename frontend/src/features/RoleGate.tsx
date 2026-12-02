import { useEffect, useState, type ReactNode } from "react";
import { Navigate } from "react-router";

import { useAddRole } from "@/api/auth";
import type { Role } from "@/api/types";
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
import { preferredRole, rememberRole } from "@/features/activeRole";
import { useCurrentUser } from "@/features/currentUser";
import { ROLE_LABELS, todayIso } from "@/lib/format";

const ROLE_PITCH: Record<Role, string> = {
  tutor: "Приглашайте учеников, задавайте цену и длительность занятий.",
  student: "Принимайте приглашения репетиторов и решайте, что видят родители.",
  parent:
    "Следите за занятиями детей и управляйте профилем ребёнка без аккаунта.",
};

/** /app: open the role used last time. */
export function AppIndex() {
  const me = useCurrentUser();
  const role = preferredRole(me.roles);
  return <Navigate to={role ? `/app/${role}` : "/app/profile"} replace />;
}

/** Shows the page of a role the user has, or offers to add that role. */
export function RoleGate({
  role,
  children,
}: {
  role: Role;
  children: ReactNode;
}) {
  const me = useCurrentUser();
  const hasRole = me.roles.includes(role);

  useEffect(() => {
    if (hasRole) rememberRole(role);
  }, [hasRole, role]);

  return hasRole ? children : <AddRoleCard role={role} />;
}

function AddRoleCard({ role }: { role: Role }) {
  const addRole = useAddRole();
  const [birthDate, setBirthDate] = useState("");

  return (
    <Card className="mx-auto w-full max-w-lg">
      <CardHeader>
        <CardTitle>Роль «{ROLE_LABELS[role]}» ещё не добавлена</CardTitle>
        <CardDescription>{ROLE_PITCH[role]}</CardDescription>
      </CardHeader>
      <CardContent>
        <FormError error={addRole.error} />
        {role === "student" ? (
          <Field
            label="Дата рождения"
            hint="С 18 лет вы сами решаете, что видят родители."
          >
            <Input
              type="date"
              max={todayIso()}
              value={birthDate}
              onChange={(event) => setBirthDate(event.target.value)}
            />
          </Field>
        ) : null}
        <Button
          onClick={() =>
            addRole.mutate({
              role,
              birth_date: role === "student" && birthDate ? birthDate : null,
            })
          }
          disabled={addRole.isPending}
        >
          Добавить роль
        </Button>
      </CardContent>
    </Card>
  );
}
