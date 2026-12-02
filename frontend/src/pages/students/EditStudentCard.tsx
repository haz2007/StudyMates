import { useState, type FormEvent } from "react";

import { useUpdateStudent } from "@/api/students";
import type { StudentDetail } from "@/api/types";
import { FormError } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { todayIso } from "@/lib/format";

/** A child without an account: the managing parent edits the profile. */
export function EditStudentCard({ student }: { student: StudentDetail }) {
  const update = useUpdateStudent(student.id);
  const [fullName, setFullName] = useState(student.full_name);
  const [birthDate, setBirthDate] = useState(student.birth_date ?? "");
  const [error, setError] = useState<string>();

  function submit(event: FormEvent) {
    event.preventDefault();
    const name = fullName.trim();
    setError(name ? undefined : "Укажите имя.");
    if (!name) return;
    update.mutate({ full_name: name, birth_date: birthDate || null });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Профиль ребёнка</CardTitle>
      </CardHeader>
      <form onSubmit={submit} noValidate>
        <CardContent>
          <FormError error={update.error} />
          {update.isSuccess ? <Alert>Сохранено.</Alert> : null}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Имя" error={error}>
              <Input
                maxLength={100}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            </Field>
            <Field label="Дата рождения">
              <Input
                type="date"
                max={todayIso()}
                value={birthDate}
                onChange={(event) => setBirthDate(event.target.value)}
              />
            </Field>
          </div>
          <Button
            type="submit"
            className="self-start"
            disabled={update.isPending}
          >
            Сохранить
          </Button>
        </CardContent>
      </form>
    </Card>
  );
}
