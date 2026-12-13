import { lazy, Suspense } from "react";
import { LogOut } from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { isRole, preferredRole, ROLES } from "@/features/activeRole";
import { useCurrentUser } from "@/features/currentUser";
import { ROLE_LABELS } from "@/lib/format";
import { cn } from "@/lib/utils";

const LessonDrawer = lazy(() =>
  import("./LessonDrawer").then((module) => ({ default: module.LessonDrawer })),
);

const PEOPLE_LABEL = {
  tutor: "Ученики",
  student: "Репетиторы",
  parent: "Дети",
};

export function AppLayout() {
  const me = useCurrentUser();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const roles = ROLES.filter((role) => me.roles.includes(role));
  const routeRole = pathname.split("/")[2];
  const role =
    isRole(routeRole) && roles.includes(routeRole)
      ? routeRole
      : preferredRole(roles);
  const oldLessonsTab =
    (routeRole === "tutor" || routeRole === "student") &&
    new URLSearchParams(search).get("tab") === "lessons";
  const sections = [
    { label: "Главная", href: "/app", active: pathname === "/app" },
    {
      label: "Расписание",
      href: "/app/schedule",
      active:
        pathname.startsWith("/app/schedule") || pathname.endsWith("/schedule"),
    },
    {
      label: "Занятия",
      href: "/app/lessons",
      active:
        pathname.startsWith("/app/lessons") ||
        pathname === "/app/payments" ||
        oldLessonsTab,
    },
    ...(role
      ? [
          {
            label: PEOPLE_LABEL[role],
            href: `/app/${role}`,
            active:
              !oldLessonsTab &&
              (pathname === `/app/${role}` ||
                (pathname.startsWith("/app/students/") &&
                  !pathname.endsWith("/schedule"))),
          },
        ]
      : []),
  ];

  return (
    <div className="sm-app min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-ink/10 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 sm:px-6">
          <Link to="/app" aria-label="StudyMates, на главную">
            <Logo className="h-8 w-auto" />
          </Link>
          <nav
            aria-label="Основные разделы"
            className="order-last flex w-full items-center gap-1 overflow-x-auto py-1 lg:order-none lg:w-auto"
          >
            {sections.map(({ label, href, active }) => (
              <Link
                key={href}
                to={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "shrink-0 rounded-full px-3 py-2 text-sm font-bold transition-colors",
                  active
                    ? "bg-brand-50 text-brand-600"
                    : "text-ink-muted hover:bg-surface hover:text-ink",
                )}
              >
                {label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-1">
            {roles.length > 1 ? (
              <select
                aria-label="Роль"
                value={role ?? ""}
                onChange={(event) =>
                  void navigate(`/app/${event.target.value}`)
                }
                className="max-w-32 rounded-lg border border-ink/10 bg-white px-2 py-1.5 text-xs font-semibold"
              >
                {roles.map((item) => (
                  <option value={item} key={item}>
                    {ROLE_LABELS[item]}
                  </option>
                ))}
              </select>
            ) : null}
            <Button asChild variant="ghost" size="sm">
              <NavLink to="/app/profile" aria-label="Профиль" title="Профиль">
                <span
                  aria-hidden="true"
                  className="grid size-7 place-items-center rounded-full bg-brand-50 text-xs font-extrabold text-brand-600"
                >
                  {me.full_name.trim().charAt(0).toUpperCase()}
                </span>
                <span className="hidden sm:inline">Профиль</span>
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
      <main className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:gap-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
      {new URLSearchParams(search).has("lesson") ? (
        <Suspense fallback={null}>
          <LessonDrawer />
        </Suspense>
      ) : null}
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
