import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { useConfirmPasswordReset } from "@/api/auth";
import { AuthLayout } from "@/components/AuthLayout";
import { FormError } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  passwordError,
} from "@/lib/validation";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const confirm = useConfirmPasswordReset();
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<{ password?: string; repeat?: string }>(
    {},
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = {
      password: passwordError(password),
      repeat: password === repeat ? undefined : "Пароли не совпадают.",
    };
    setErrors(found);
    if (!found.password && !found.repeat) confirm.mutate({ token, password });
  }

  const footer = (
    <Link to="/login" className="font-bold text-brand-500 hover:underline">
      Вернуться ко входу
    </Link>
  );

  if (!token) {
    return (
      <AuthLayout title="Новый пароль" footer={footer}>
        <Alert tone="error">
          В ссылке нет кода. Откройте ссылку из письма целиком или{" "}
          <Link to="/forgot-password" className="font-bold underline">
            запросите новую
          </Link>
          .
        </Alert>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Новый пароль"
      description="После смены пароля все устройства выйдут из аккаунта."
      footer={footer}
    >
      {confirm.isSuccess ? (
        <div className="flex flex-col gap-4">
          <Alert>Пароль изменён. Войдите с новым паролем.</Alert>
          <Button asChild size="lg">
            <Link to="/login">Войти</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          <FormError error={confirm.error} />
          <Field
            label="Новый пароль"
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
          <Field label="Повторите пароль" error={errors.repeat}>
            <Input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_PASSWORD_LENGTH}
              value={repeat}
              onChange={(event) => setRepeat(event.target.value)}
            />
          </Field>
          <Button type="submit" size="lg" disabled={confirm.isPending}>
            {confirm.isPending ? "Сохраняем…" : "Сохранить пароль"}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
