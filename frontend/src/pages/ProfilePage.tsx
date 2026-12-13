import { CalendarClock, Globe2, Mail } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { useAddRole, useUpdateMe } from "@/api/auth";
import type { Me, Role } from "@/api/types";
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
import { Badge } from "@/components/ui/badge";
import { Tabs } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { ROLES } from "@/features/activeRole";
import { useReturnState } from "@/features/returnTo";
import { useCurrentUser } from "@/features/currentUser";
import { ROLE_LABELS, todayIso } from "@/lib/format";
import { parseSubjects } from "@/lib/subjects";

import { TransferSettings } from "./payments/TransferSettings";
import { NotificationSettings } from "./NotificationSettings";

export function ProfilePage() {
  const me = useCurrentUser();
  const initials = me.full_name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
  const tabs = [
    {
      id: "personal",
      label: "Личные данные",
      content: <ProfileForm key="personal" me={me} section="personal" />,
    },
    ...(me.tutor
      ? [
          {
            id: "booking",
            label: "Запись и отмена",
            content: <ProfileForm key="booking" me={me} section="booking" />,
          },
        ]
      : []),
    ...(me.student
      ? [
          {
            id: "notifications",
            label: "Уведомления",
            content: <NotificationSettings email={me.email} />,
          },
        ]
      : []),
    ...(me.tutor
      ? [{ id: "payments", label: "Оплаты", content: <TransferSettings /> }]
      : []),
    { id: "roles", label: "Роли", content: <RolesCard me={me} /> },
  ];

  return (
    <>
      <section className="flex flex-wrap items-center gap-4 rounded-2xl border border-brand-300/40 bg-linear-to-br from-brand-50 to-white p-5 sm:gap-6 sm:p-7">
        <span
          aria-hidden="true"
          className="grid size-16 shrink-0 place-items-center rounded-2xl bg-brand-600 text-xl font-extrabold text-white sm:size-20 sm:text-2xl"
        >
          {initials}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="text-sm font-bold text-brand-600">Профиль</h1>
          <p className="text-2xl font-extrabold tracking-tight sm:text-3xl">
            {me.full_name}
          </p>
          <p className="mt-1 flex items-center gap-2 text-sm text-ink-muted">
            <Mail className="size-4 shrink-0" aria-hidden="true" />
            <span className="break-all">{me.email}</span>
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {me.roles.map((item) => (
              <Badge key={item} tone="success">
                {ROLE_LABELS[item]}
              </Badge>
            ))}
            <span className="inline-flex items-center gap-1 text-xs text-ink-muted">
              <Globe2 className="size-3.5" aria-hidden="true" />
              {me.timezone.replaceAll("_", " ")}
            </span>
          </div>
        </div>
      </section>
      <Tabs label="Настройки профиля" tabs={tabs} />
    </>
  );
}

function RolesCard({ me }: { me: Me }) {
  return (
    <>
      {me.roles.length ? (
        <Card>
          <CardTitle>Ваши роли</CardTitle>
          <div className="flex flex-wrap gap-2">
            {me.roles.map((role) => (
              <Button key={role} asChild variant="outline" size="sm">
                <Link to={`/app/${role}`}>{ROLE_LABELS[role]}</Link>
              </Button>
            ))}
          </div>
        </Card>
      ) : null}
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

function ProfileForm({
  me,
  section,
}: {
  me: Me;
  section: "personal" | "booking";
}) {
  const personal = section === "personal";
  const returnState = useReturnState();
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
    if (!personal) {
      const hours = Number(lateHours);
      if (
        !lateHours.trim() ||
        !Number.isInteger(hours) ||
        hours < 0 ||
        hours > 168
      ) {
        setError("Введите целое число от 0 до 168.");
        return;
      }
      setError(undefined);
      update.mutate({
        subjects: parseSubjects(subjects),
        auto_confirm: autoConfirm,
        late_cancel_hours: hours,
      });
      return;
    }
    const name = fullName.trim();
    setError(name ? undefined : "Укажите имя.");
    if (!name) return;
    update.mutate({
      full_name: name,
      timezone,
      ...(me.student && birthDate !== (me.student.birth_date ?? "")
        ? { birth_date: birthDate || null }
        : {}),
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {personal ? "Личные данные" : "Настройки занятий"}
        </CardTitle>
      </CardHeader>
      <form onSubmit={submit} noValidate>
        <CardContent>
          <FormError error={update.error} />
          {update.isSuccess ? <Alert>Сохранено.</Alert> : null}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {personal ? (
              <>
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
              </>
            ) : null}
            {!personal ? (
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
            {!personal ? (
              <Field
                label="Поздняя отмена, часов"
                error={error}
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
            {!personal ? (
              <Checkbox
                className="sm:col-span-2"
                label="Подтверждать записи учеников и родителей автоматически"
                checked={autoConfirm}
                onChange={(event) => setAutoConfirm(event.target.checked)}
              />
            ) : null}
            {personal && me.student ? (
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
          {!personal ? (
            <Link
              to="/app/schedule/rules?tab=rules"
              state={returnState}
              className="inline-flex items-center gap-2 self-start text-sm font-semibold text-brand-600 underline"
            >
              <CalendarClock className="size-4" aria-hidden="true" />
              Рабочие часы и правила расписания
            </Link>
          ) : null}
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
          Можно вести занятия и следить за учёбой ребёнка из одного аккаунта.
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
