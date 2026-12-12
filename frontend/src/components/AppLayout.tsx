import { CalendarDays, House, LogOut, UserRound } from "lucide-react";
import { Link, NavLink, Outlet } from "react-router";

import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { ROLES } from "@/features/activeRole";
import { useCurrentUser } from "@/features/currentUser";
import { ROLE_LABELS } from "@/lib/format";
import { cn } from "@/lib/utils";

function navClass({ isActive }: { isActive: boolean }) {
  return cn(
    "rounded-lg px-3 py-1.5 text-sm font-bold transition-colors",
    isActive
      ? "bg-white text-brand-600 shadow-sm"
      : "text-ink-muted hover:text-ink",
  );
}

export function AppLayout() {
  const me = useCurrentUser();
  const roles = ROLES.filter((role) => me.roles.includes(role));

  return (
    <div className="sm-app min-h-dvh">
      <header className="border-b border-ink/10 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-3 px-4 py-3 sm:px-6">
          <Link to="/app" aria-label="StudyMates, на главную">
            <Logo className="h-8 w-auto" />
          </Link>
          {roles.length > 0 ? (
            <nav
              aria-label="Роль"
              className="order-last flex w-full gap-1 rounded-xl bg-surface p-1 sm:order-none sm:w-auto"
            >
              {roles.map((role) => (
                <NavLink key={role} to={`/app/${role}`} className={navClass}>
                  {ROLE_LABELS[role]}
                </NavLink>
              ))}
            </nav>
          ) : null}
          <div className="ml-auto flex min-w-0 items-center gap-1">
            <Button asChild variant="ghost" size="sm">
              <NavLink to="/app" end>
                <House aria-hidden="true" />
                <span className="hidden sm:inline">Главная</span>
                <span className="sr-only sm:hidden">Главная</span>
              </NavLink>
            </Button>
            <Button asChild variant="ghost" size="sm">
              <NavLink to="/app/schedule">
                <CalendarDays aria-hidden="true" />
                <span className="hidden sm:inline">Расписание</span>
                <span className="sr-only sm:hidden">Расписание</span>
              </NavLink>
            </Button>
            <Button asChild variant="ghost" size="sm">
              <NavLink to="/app/profile" aria-label="Профиль">
                <UserRound aria-hidden="true" />
                <span className="hidden max-w-36 truncate md:inline">
                  {me.full_name}
                </span>
              </NavLink>
            </Button>
            <Button asChild variant="ghost" size="icon">
              <Link to="/logout" aria-label="Выйти" title="Выйти">
                <LogOut aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
    </div>
  );
}

export function PageHeader({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col gap-1">
      <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
        {title}
      </h1>
      {description ? <p className="text-ink-muted">{description}</p> : null}
    </div>
  );
}
