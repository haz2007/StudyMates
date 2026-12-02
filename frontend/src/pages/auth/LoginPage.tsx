import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { useLogin } from "@/api/auth";
import { AuthLayout } from "@/components/AuthLayout";
import { FormError } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { safeNext, withNext } from "@/features/redirect";

export function LoginPage() {
  const [params] = useSearchParams();
  const next = params.get("next");
  const navigate = useNavigate();
  const login = useLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate(
      { email: email.trim(), password },
      { onSuccess: () => navigate(safeNext(next), { replace: true }) },
    );
  }

  return (
    <AuthLayout
      title="Вход"
      description="Рады видеть вас снова."
      footer={
        <>
          Нет аккаунта?{" "}
          <Link
            to={withNext("/register", next)}
            className="font-bold text-brand-500 hover:underline"
          >
            Зарегистрироваться
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <FormError error={login.error} />
        <Field label="Email">
          <Input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </Field>
        <Field label="Пароль">
          <Input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
        <Button type="submit" size="lg" disabled={login.isPending}>
          {login.isPending ? "Входим…" : "Войти"}
        </Button>
        <Link
          to="/forgot-password"
          className="self-center text-sm font-semibold text-brand-500 hover:underline"
        >
          Забыли пароль?
        </Link>
      </form>
    </AuthLayout>
  );
}
