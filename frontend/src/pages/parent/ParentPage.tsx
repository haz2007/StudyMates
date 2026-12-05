import { ChevronRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { useChildren, useCreateChild } from "@/api/students";
import type { ChildItem } from "@/api/types";
import { PageHeader } from "@/components/AppLayout";
import {
  EmptyState,
  FormError,
  Loading,
  QueryError,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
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
import { Tabs } from "@/components/ui/tabs";
import { plural, todayIso } from "@/lib/format";
import { permissionsSummary } from "@/lib/permissions";

export function ParentPage() {
  return (
    <>
      <PageHeader
        title="Кабинет родителя"
        description="Дети, их репетиторы и ваш доступ к их учёбе."
      />
      <Tabs
        label="Кабинет родителя"
        tabs={[
          { id: "children", label: "Дети", content: <ChildrenCard /> },
          { id: "add", label: "Добавить ребёнка", content: <AddChildCard /> },
        ]}
      />
    </>
  );
}

function ChildrenCard() {
  const { data, isPending, error, refetch } = useChildren();

  return (
    <Card>
      <CardHeader>
        <CardTitle>Дети</CardTitle>
      </CardHeader>
      {isPending ? (
        <Loading />
      ) : error ? (
        <QueryError error={error} onRetry={() => void refetch()} />
      ) : data.length === 0 ? (
        <EmptyState>
          Здесь появятся дети: добавьте ребёнка на вкладке «Добавить ребёнка»
          или откройте приглашение от репетитора или ученика.
        </EmptyState>
      ) : (
        <ul className="flex flex-col divide-y divide-ink/5">
          {data.map((child) => (
            <ChildRow key={child.link_id} child={child} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function ChildRow({ child }: { child: ChildItem }) {
  if (child.consent_status === "pending" || !child.student) {
    return (
      <li className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-bold">{child.full_name}</span>
          <Badge tone="warning">ждёт согласия</Badge>
        </div>
        <p className="text-sm text-ink-muted">
          Данные откроются, когда ученик подтвердит доступ в своём кабинете.
        </p>
      </li>
    );
  }

  const tutors = child.student.tutorings.length;
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <Link
        to={`/app/students/${child.student_id}`}
        className="group flex items-center gap-3"
      >
        <div className="flex flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold group-hover:text-brand-500">
              {child.full_name}
            </span>
            {child.student.has_account ? null : <Badge>без аккаунта</Badge>}
          </div>
          <span className="text-sm text-ink-muted">
            {tutors === 0
              ? "Репетиторов пока нет"
              : `${tutors} ${plural(tutors, ["репетитор", "репетитора", "репетиторов"])}`}{" "}
            · {permissionsSummary(child.permissions)}
          </span>
        </div>
        <ChevronRight aria-hidden="true" className="size-5 text-ink-muted" />
      </Link>
    </li>
  );
}

function AddChildCard() {
  const create = useCreateChild();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [error, setError] = useState<string>();

  function submit(event: FormEvent) {
    event.preventDefault();
    const name = fullName.trim();
    setError(name ? undefined : "Укажите имя ребёнка.");
    if (!name) return;
    create.mutate(
      { full_name: name, birth_date: birthDate || null },
      { onSuccess: (child) => navigate(`/app/students/${child.id}`) },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Добавить ребёнка без аккаунта</CardTitle>
        <CardDescription>
          Для малышей, которым рано заводить свой аккаунт: профилем управляете
          вы. Чтобы подключить репетитора, откройте его ссылку-приглашение и
          выберите ребёнка.
        </CardDescription>
      </CardHeader>
      <form onSubmit={submit} noValidate>
        <CardContent>
          <FormError error={create.error} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Имя ребёнка" error={error}>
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
            disabled={create.isPending}
          >
            {create.isPending ? "Добавляем…" : "Добавить"}
          </Button>
        </CardContent>
      </form>
    </Card>
  );
}
