import { useState, type FormEvent } from "react";

import { useCreateInvitation } from "@/api/invitations";
import { CopyLink } from "@/components/CopyLink";
import { FormError } from "@/components/states";
import { TermsFields } from "@/components/TermsFields";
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
import { EMPTY_TERMS, parseTerms, type TermsErrors } from "@/lib/terms";
import { emailError } from "@/lib/validation";

export function InviteStudentCard({
  subjects,
}: {
  subjects: readonly string[];
}) {
  const create = useCreateInvitation();
  const [terms, setTerms] = useState({
    ...EMPTY_TERMS,
    subject: subjects[0] ?? "",
  });
  const [studentName, setStudentName] = useState("");
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<TermsErrors & { email?: string }>({});

  function submit(event: FormEvent) {
    event.preventDefault();
    const parsed = parseTerms(terms);
    const emailProblem = email.trim() ? emailError(email) : undefined;
    setErrors({ ...parsed.errors, email: emailProblem });
    if (!parsed.terms || emailProblem) return;
    create.mutate({
      kind: "student",
      ...parsed.terms,
      student_name: studentName.trim() || null,
      email: email.trim() || null,
    });
  }

  function reset() {
    create.reset();
    setStudentName("");
    setEmail("");
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Пригласить ученика</CardTitle>
        <CardDescription>
          Ученик откроет ссылку, войдёт или зарегистрируется — и появится в
          списке с этими условиями. Родитель может принять приглашение за
          ребёнка.
        </CardDescription>
      </CardHeader>
      {create.data ? (
        <CardContent>
          <CopyLink url={create.data.url} label="Ссылка-приглашение" />
          {create.data.invitation.email ? (
            <p className="text-sm text-ink-muted">
              Мы также отправили её на {create.data.invitation.email}.
            </p>
          ) : null}
          <Button variant="outline" className="self-start" onClick={reset}>
            Пригласить ещё
          </Button>
        </CardContent>
      ) : (
        <form onSubmit={submit} noValidate>
          <CardContent>
            <FormError error={create.error} />
            <TermsFields
              value={terms}
              onChange={setTerms}
              errors={errors}
              subjects={subjects}
            />
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field
                label="Имя ученика"
                hint="Чтобы узнать приглашение в списке."
              >
                <Input
                  maxLength={100}
                  value={studentName}
                  onChange={(event) => setStudentName(event.target.value)}
                />
              </Field>
              <Field
                label="Email ученика"
                hint="Необязательно: пришлём ссылку письмом."
                error={errors.email}
              >
                <Input
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </Field>
            </div>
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
