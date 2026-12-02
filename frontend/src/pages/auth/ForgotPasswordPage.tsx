import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { useRequestPasswordReset } from "@/api/auth";
import { AuthLayout } from "@/components/AuthLayout";
import { FormError } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { emailError } from "@/lib/validation";

export function ForgotPasswordPage() {
  const request = useRequestPasswordReset();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string>();

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = emailError(email);
    setError(found);
    if (!found) request.mutate(email.trim());
  }

  return (
    <AuthLayout
      title="Восстановление пароля"
      description="Пришлём на почту ссылку для нового пароля."
      footer={
        <Link to="/login" className="font-bold text-brand-500 hover:underline">
          Вернуться ко входу
        </Link>
      }
    >
      {request.isSuccess ? (
        // The same answer for any email: the page does not reveal who is registered.
        <Alert>
          Если такой email зарегистрирован, письмо уже в пути. Ссылка действует
          час.
        </Alert>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          <FormError error={request.error} />
          <Field label="Email" error={error}>
            <Input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Button type="submit" size="lg" disabled={request.isPending}>
            {request.isPending ? "Отправляем…" : "Отправить ссылку"}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
