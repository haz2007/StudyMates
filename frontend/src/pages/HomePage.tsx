import { Link } from "react-router";

import { useMe } from "@/api/auth";
import { ApiStatus } from "@/components/ApiStatus";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";

export function HomePage() {
  const { data: me, isPending } = useMe();

  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col items-center justify-center gap-8 px-4 text-center">
      <Logo className="h-14 w-auto" />
      <div className="flex flex-col gap-3">
        <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
          Занятия с репетитором — без хаоса в расписании
        </h1>
        <p className="text-lg text-ink-muted">
          StudyMates сам находит время для уроков с учётом пар, дороги и ваших
          правил, напоминает о занятиях и держит домашку, оценки и оплату в
          одном месте.
        </p>
      </div>
      <div className="flex min-h-12 flex-wrap justify-center gap-3">
        {isPending ? null : me ? (
          <Button asChild size="lg">
            <Link to="/app">Открыть кабинет</Link>
          </Button>
        ) : (
          <>
            <Button asChild size="lg">
              <Link to="/register">Создать аккаунт</Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link to="/login">Войти</Link>
            </Button>
          </>
        )}
      </div>
      <ApiStatus />
    </main>
  );
}
