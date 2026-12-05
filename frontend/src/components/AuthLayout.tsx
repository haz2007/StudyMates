import type { ReactNode } from "react";
import { Link } from "react-router";

import { Logo } from "@/components/Logo";
import { Card, CardDescription, CardHeader } from "@/components/ui/card";

type Props = {
  title: string;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
};

export function AuthLayout({ title, description, children, footer }: Props) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center gap-6 px-4 py-10">
      <Link to="/" className="self-center" aria-label="На главную">
        <Logo className="h-10 w-auto" />
      </Link>
      <Card>
        <CardHeader>
          <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
          {description ? (
            <CardDescription>{description}</CardDescription>
          ) : null}
        </CardHeader>
        {children}
      </Card>
      {footer ? (
        <div className="text-center text-sm text-ink-muted">{footer}</div>
      ) : null}
    </main>
  );
}
