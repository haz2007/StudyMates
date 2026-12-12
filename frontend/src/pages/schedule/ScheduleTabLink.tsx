import type { ReactNode } from "react";
import { Link } from "react-router";

export function ScheduleTabLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link
      to={to}
      className="inline-flex shrink-0 items-center rounded-lg px-3.5 py-2 text-sm font-semibold whitespace-nowrap text-ink-muted hover:bg-white/60 hover:text-ink"
    >
      {children}
    </Link>
  );
}
