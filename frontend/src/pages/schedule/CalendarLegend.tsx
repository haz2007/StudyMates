import type { CSSProperties } from "react";

import { cn } from "@/lib/utils";

export type LegendItem = {
  label: string;
  className?: string;
  style: CSSProperties;
};

/** What a calendar's colours mean, as small swatches. */
export function CalendarLegend({
  items,
  note,
}: {
  items: LegendItem[];
  note?: string;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-ink-muted">
      {note ? <p>{note}</p> : null}
      <ul
        aria-label="Обозначения"
        className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
      >
        {items.map((item) => (
          <li key={item.label} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={cn(
                "inline-block size-3.5 shrink-0 rounded border border-transparent",
                item.className,
              )}
              style={item.style}
            />
            {item.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
