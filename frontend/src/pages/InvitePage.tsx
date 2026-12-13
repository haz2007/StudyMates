import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useMe } from "@/api/auth";
import { ApiError, errorMessage } from "@/api/errors";
import { useAcceptInvitation, useInvitationPreview } from "@/api/invitations";
import { useChildren } from "@/api/students";
import type { InvitationPreview, Me } from "@/api/types";
import { AuthLayout } from "@/components/AuthLayout";
import { FormError, Loading } from "@/components/states";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { withNext } from "@/features/redirect";
import {
  LESSON_FORMAT_LABELS,
  formatDateTime,
  formatDuration,
} from "@/lib/format";
import { formatRubles } from "@/lib/money";
import { permissionsSummary } from "@/lib/permissions";
import { cn } from "@/lib/utils";

const CLOSED: Record<
  Exclude<InvitationPreview["status"], "pending">,
  string
> = {
  accepted: "Это приглашение уже принято.",
  expired: "Срок действия приглашения истёк. Попросите прислать новое.",
  revoked: "Приглашение отменено.",
};

export function InvitePage() {
  const { token = "" } = useParams();
  const preview = useInvitationPreview(token);
  const me = useMe();
  const here = `/invite/${token}`;
  const footer = (
    <Link
      className="font-semibold text-brand-600 underline"
      to={me.data ? "/app" : "/"}
    >
      {me.data ? "В кабинет" : "На сайт StudyMates"}
    </Link>
  );

  if (preview.isPending || me.isPending) {
    return (
      <AuthLayout title="Приглашение" footer={footer}>
        <Loading />
      </AuthLayout>
    );
  }
  if (preview.error) {
    const notFound =
      preview.error instanceof ApiError && preview.error.status === 404;
    return (
      <AuthLayout title="Приглашение" footer={footer}>
        <Alert tone="error">
          {notFound
            ? "Приглашение не найдено. Проверьте, что ссылка скопирована целиком."
            : errorMessage(preview.error)}
        </Alert>
      </AuthLayout>
    );
  }

  const invitation = preview.data;
  const title =
    invitation.kind === "student"
      ? `${invitation.inviter_name} приглашает на занятия`
      : `${invitation.inviter_name} приглашает вас как родителя`;

  return (
    <AuthLayout title={title} footer={footer}>
      <Offer invitation={invitation} />
      {invitation.status !== "pending" ? (
        <Alert tone="error">{CLOSED[invitation.status]}</Alert>
      ) : me.data ? (
        <AcceptForm token={token} invitation={invitation} me={me.data} />
      ) : (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-ink-muted">
            Чтобы принять приглашение, войдите или создайте аккаунт — это
            минута.
          </p>
          <Button asChild size="lg">
            <Link
              to={`${withNext("/register", here)}&role=${invitation.kind === "student" ? "student" : "parent"}`}
            >
              Создать аккаунт
            </Link>
          </Button>
          <Button asChild variant="outline" size="lg">
            <Link to={withNext("/login", here)}>У меня есть аккаунт</Link>
          </Button>
        </div>
      )}
    </AuthLayout>
  );
}

function Offer({ invitation }: { invitation: InvitationPreview }) {
  const rows: [string, string][] = [];
  const terms = invitation.student_terms;
  if (invitation.kind === "student" && terms) {
    rows.push(
      ["Предмет", terms.subject],
      ["Цена занятия", formatRubles(terms.price_kopecks)],
      ["Длительность", formatDuration(terms.duration_minutes)],
      ["Формат", LESSON_FORMAT_LABELS[terms.format]],
    );
  } else {
    rows.push(["Ученик", invitation.student_name ?? "—"]);
    if (invitation.permissions) {
      rows.push(["Доступ", permissionsSummary(invitation.permissions)]);
    }
  }
  if (invitation.status === "pending") {
    rows.push(["Действует до", formatDateTime(invitation.expires_at)]);
  }

  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 rounded-xl bg-surface p-4 text-sm">
      {rows.map(([term, value]) => (
        <div key={term} className="contents">
          <dt className="text-ink-muted">{term}</dt>
          <dd className="font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function AcceptForm({
  token,
  invitation,
  me,
}: {
  token: string;
  invitation: InvitationPreview;
  me: Me;
}) {
  const accept = useAcceptInvitation();
  const navigate = useNavigate();
  const isParent = me.roles.includes("parent");
  const children = useChildren(invitation.kind === "student" && isParent);
  // A parent can accept a tutor's invitation for a child whose profile they manage.
  const managed =
    invitation.kind === "student" && isParent
      ? (children.data ?? []).filter((child) =>
          child.student?.allowed_actions.includes("student.edit"),
        )
      : [];
  const [studentId, setStudentId] = useState<string | null>(null);

  function submit() {
    accept.mutate(
      { token, student_id: studentId },
      {
        onSuccess: (result) => {
          if (result.kind === "guardian") navigate("/app/parent");
          else if (studentId) navigate(`/app/students/${result.student_id}`);
          else navigate("/app/student");
        },
      },
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <FormError error={accept.error} />
      {managed.length > 0 ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-bold">Для кого?</legend>
          {[
            { id: null, name: `Для себя (${me.full_name})` },
            ...managed.map((child) => ({
              id: child.student_id,
              name: child.full_name,
            })),
          ].map((option) => (
            <label
              key={option.id ?? "self"}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-sm",
                studentId === option.id
                  ? "border-brand-500 bg-brand-50"
                  : "border-ink/15",
              )}
            >
              <input
                type="radio"
                name="student"
                className="accent-brand-500"
                checked={studentId === option.id}
                onChange={() => setStudentId(option.id)}
              />
              {option.name}
            </label>
          ))}
        </fieldset>
      ) : null}
      {invitation.kind === "guardian" && !isParent ? (
        <p className="text-sm text-ink-muted">
          В вашем аккаунте появится роль «Родитель».
        </p>
      ) : null}
      {invitation.kind === "student" &&
      !me.roles.includes("student") &&
      !studentId ? (
        <p className="text-sm text-ink-muted">
          В вашем аккаунте появится роль «Ученик».
        </p>
      ) : null}
      <Button size="lg" onClick={submit} disabled={accept.isPending}>
        {accept.isPending ? "Принимаем…" : "Принять приглашение"}
      </Button>
      <p className="text-center text-xs text-ink-muted">
        Вы вошли как {me.email}.
      </p>
    </div>
  );
}
