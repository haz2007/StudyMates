import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { useAddRole, useUpdateMe } from "@/api/auth";
import type { Me, Role } from "@/api/types";
import { PageHeader } from "@/components/AppLayout";
import { RolePicker } from "@/components/RolePicker";
import { FormError } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { ROLES } from "@/features/activeRole";
import { useCurrentUser } from "@/features/currentUser";
import { ROLE_LABELS, todayIso } from "@/lib/format";
import { parseSubjects } from "@/lib/subjects";

export function ProfilePage() {
  const me = useCurrentUser();
  return (
    <>
      <PageHeader title="Профиль" description={me.email} />
      <ProfileForm me={me} />
      {me.roles.length < ROLES.length ? <AddRoleCard me={me} /> : null}
    </>
  );
}

function timeZones(current: string): string[] {
  const zones =
    typeof Intl.supportedValuesOf === "function"
      ? Intl.supportedValuesOf("timeZone")
      : [];
  return zones.includes(current) ? zones : [current, ...zones];
}

function ProfileForm({ me }: { me: Me }) {
  const update = useUpdateMe();
  const zones = useMemo(() => timeZones(me.timezone), [me.timezone]);
  const [fullName, setFullName] = useState(me.full_name);
  const [timezone, setTimezone] = useState(me.timezone);
  const [subjects, setSubjects] = useState(me.tutor?.subjects.join(", ") ?? "");
  const [birthDate, setBirthDate] = useState(me.student?.birth_date ?? "");
  const [autoConfirm, setAutoConfirm] = useState(
    me.tutor?.auto_confirm ?? false,
  );
  const [lateHours, setLateHours] = useState(
    String(me.tutor?.late_cancel_hours ?? 24),
  );
  const [error, setError] = useState<string>();

  function submit(event: FormEvent) {
    event.preventDefault();
    const name = fullName.trim();
    setError(name ? undefined : "Укажите имя.");
    if (!name) return;
    update.mutate({
      full_name: name,
      timezone,
      ...(me.tutor
        ? {
            subjects: parseSubjects(subjects),
            auto_confirm: autoConfirm,
            late_cancel_hours: Math.min(
              168,
              Math.max(0, Math.round(Number(lateHours) || 0)),
            ),
          }
        : {}),
      ...(me.student && birthDate !== (me.student.birth_date ?? "")
        ? { birth_date: birthDate || null }
        : {}),
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Личные данные</CardTitle>
      </CardHeader>
      <form onSubmit={submit} noValidate>
        <CardContent>
          <FormError error={update.error} />
          {update.isSuccess ? <Alert>Сохранено.</Alert> : null}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Имя и фамилия" error={error}>
              <Input
                autoComplete="name"
                maxLength={100}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            </Field>
            <Field
              label="Часовой пояс"
              hint="Время занятий и напоминаний показывается в нём."
            >
              <Select
                value={timezone}
                onChange={(event) => setTimezone(event.target.value)}
              >
                {zones.map((zone) => (
                  <option key={zone} value={zone}>
                    {zone.replaceAll("_", " ")}
                  </option>
                ))}
              </Select>
            </Field>
            {me.tutor ? (
              <Field
                label="Предметы"
                hint="Через запятую: подставляются в приглашения."
              >
                <Input
                  value={subjects}
                  onChange={(event) => setSubjects(event.target.value)}
                />
              </Field>
            ) : null}
            {me.tutor ? (
              <Field
                label="Поздняя отмена, часов"
                hint="Отмена учеником позже этого срока до занятия помечается поздней."
              >
                <Input
                  type="number"
                  min={0}
                  max={168}
                  value={lateHours}
                  onChange={(event) => setLateHours(event.target.value)}
                />
              </Field>
            ) : null}
            {me.tutor ? (
              <Checkbox
                className="sm:col-span-2"
                label="Подтверждать записи учеников и родителей автоматически"
                checked={autoConfirm}
                onChange={(event) => setAutoConfirm(event.target.checked)}
              />
            ) : null}
            {me.student ? (
              <Field
                label="Дата рождения"
                hint="Нельзя изменить, пока к профилю привязаны родители."
              >
                <Input
                  type="date"
                  max={todayIso()}
                  value={birthDate}
                  onChange={(event) => setBirthDate(event.target.value)}
                />
              </Field>
            ) : null}
          </div>
          <Button
            type="submit"
            className="self-start"
            disabled={update.isPending}
          >
            {update.isPending ? "Сохраняем…" : "Сохранить"}
          </Button>
        </CardContent>
      </form>
    </Card>
  );
}

function AddRoleCard({ me }: { me: Me }) {
  const addRole = useAddRole();
  const navigate = useNavigate();
  const available = ROLES.filter((role) => !me.roles.includes(role));
  const [role, setRole] = useState<Role>(available[0] ?? "tutor");
  const [birthDate, setBirthDate] = useState("");

  return (
    <Card>
      <CardHeader>
        <CardTitle>Добавить роль</CardTitle>
        <CardDescription>
          Например, репетитор, у которого дети тоже учатся, добавляет роль
          «Родитель». Сейчас у вас:{" "}
          {me.roles.map((item) => ROLE_LABELS[item].toLowerCase()).join(", ")}.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <FormError error={addRole.error} />
        <RolePicker
          legend="Какую роль добавить?"
          value={role}
          onChange={setRole}
          exclude={me.roles}
        />
        {role === "student" ? (
          <Field label="Дата рождения">
            <Input
              type="date"
              max={todayIso()}
              value={birthDate}
              onChange={(event) => setBirthDate(event.target.value)}
            />
          </Field>
        ) : null}
        <Button
          className="self-start"
          disabled={addRole.isPending}
          onClick={() =>
            addRole.mutate(
              {
                role,
                birth_date: role === "student" && birthDate ? birthDate : null,
              },
              { onSuccess: () => navigate(`/app/${role}`) },
            )
          }
        >
          Добавить роль «{ROLE_LABELS[role]}»
        </Button>
      </CardContent>
    </Card>
  );
}
