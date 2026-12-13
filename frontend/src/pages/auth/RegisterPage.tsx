import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useRegister } from "@/api/auth";
import { invalidFields } from "@/api/errors";
import type { Role } from "@/api/types";
import { AuthLayout } from "@/components/AuthLayout";
import { RolePicker } from "@/components/RolePicker";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { isRole } from "@/features/activeRole";
import { safeNext, withNext } from "@/features/redirect";
import { browserTimeZone, todayIso } from "@/lib/format";
import {
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  emailError,
  passwordError,
} from "@/lib/validation";

type Errors = Partial<
  Record<"full_name" | "email" | "password" | "working_hours", string>
>;
const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

function validate(fullName: string, email: string, password: string): Errors {
  const errors: Errors = {
    full_name: fullName.trim() ? undefined : "Как к вам обращаться?",
    email: emailError(email),
    password: passwordError(password),
  };
  return Object.fromEntries(
    Object.entries(errors).filter(([, message]) => message),
  );
}

export function RegisterPage() {
  const [params] = useSearchParams();
  const next = params.get("next");
  const presetRole = params.get("role");
  const navigate = useNavigate();
  const register = useRegister();

  const [role, setRole] = useState<Role>(
    isRole(presetRole) ? presetRole : "tutor",
  );
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [start, setStart] = useState("10:00");
  const [end, setEnd] = useState("20:00");
  const [days, setDays] = useState([0, 1, 2, 3, 4]);
  const [errors, setErrors] = useState<Errors>({});
  const rejected = invalidFields(register.error);

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = validate(fullName, email, password);
    if (
      role === "tutor" &&
      (!days.length || !start || !end || (end !== "00:00" && start >= end))
    ) {
      found.working_hours =
        "Выберите хотя бы один рабочий день и укажите время начала и конца.";
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    register.mutate(
      {
        role,
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        timezone: browserTimeZone(),
        birth_date: role === "student" && birthDate ? birthDate : null,
        ...(role === "tutor"
          ? { working_hours: days.map((weekday) => ({ weekday, start, end })) }
          : {}),
      },
      { onSuccess: () => navigate(safeNext(next), { replace: true }) },
    );
  }

  return (
    <AuthLayout
      title="Регистрация"
      description="Одна учётная запись для всех ролей: роль можно добавить позже в профиле."
      footer={
        <>
          Уже есть аккаунт?{" "}
          <Link
            to={withNext("/login", next)}
            className="font-bold text-brand-500 hover:underline"
          >
            Войти
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <FormError error={register.error} />
        <RolePicker value={role} onChange={setRole} />
        <Field label="Имя и фамилия" error={errors.full_name}>
          <Input
            autoComplete="name"
            maxLength={100}
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
          />
        </Field>
        <Field
          label="Email"
          error={
            errors.email ??
            (rejected.has("email") ? "Такой адрес не принимается." : undefined)
          }
        >
          <Input
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </Field>
        <Field
          label="Пароль"
          hint={`Не короче ${MIN_PASSWORD_LENGTH} символов.`}
          error={errors.password}
        >
          <Input
            type="password"
            autoComplete="new-password"
            maxLength={MAX_PASSWORD_LENGTH}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
        {role === "student" ? (
          <Field
            label="Дата рождения"
            hint="Нужна, чтобы понять, кто решает о доступе родителей: с 18 лет — вы сами."
          >
            <Input
              type="date"
              max={todayIso()}
              value={birthDate}
              onChange={(event) => setBirthDate(event.target.value)}
            />
          </Field>
        ) : null}
        {role === "tutor" ? (
          <fieldset className="grid gap-3 rounded-xl border border-ink/10 p-3">
            <legend className="px-1 text-sm font-bold">Рабочие часы</legend>
            <div className="grid grid-cols-2 gap-3">
              <Field label="С">
                <Input
                  type="time"
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              </Field>
              <Field label="До">
                <Input
                  type="time"
                  value={end}
                  onChange={(event) => setEnd(event.target.value)}
                />
              </Field>
            </div>
            <div className="flex flex-wrap gap-2">
              {DAYS.map((day, weekday) => (
                <Checkbox
                  key={day}
                  label={day}
                  checked={days.includes(weekday)}
                  onChange={(event) => {
                    setDays((current) =>
                      event.target.checked
                        ? [...current, weekday].sort()
                        : current.filter((value) => value !== weekday),
                    );
                  }}
                />
              ))}
            </div>
            <p className="text-xs text-ink-muted">
              Запись будет доступна в эти часы. Изменить их можно в правилах
              расписания.
            </p>
            {errors.working_hours ? (
              <p role="alert" className="text-sm text-red-700">
                {errors.working_hours}
              </p>
            ) : null}
          </fieldset>
        ) : null}
        <Button type="submit" size="lg" disabled={register.isPending}>
          {register.isPending ? "Создаём аккаунт…" : "Создать аккаунт"}
        </Button>
      </form>
    </AuthLayout>
  );
}
