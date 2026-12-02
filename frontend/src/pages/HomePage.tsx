import { ApiStatus } from "@/components/ApiStatus";
import { Logo } from "@/components/Logo";

export function HomePage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col items-center justify-center gap-8 px-4 text-center">
      <Logo className="h-14 w-auto" />
      <div className="flex flex-col gap-3">
        <h1 className="text-3xl font-black tracking-tight sm:text-4xl">
          Занятия с репетитором — без хаоса в расписании
        </h1>
        <p className="text-lg text-ink-muted">
          StudyMates сам находит время для уроков с учётом пар, дороги и ваших
          правил, напоминает о занятиях и держит домашку, оценки и оплату в
          одном месте.
        </p>
      </div>
      <ApiStatus />
    </main>
  );
}
