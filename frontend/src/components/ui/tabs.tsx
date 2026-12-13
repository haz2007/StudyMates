import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { useSearchParams } from "react-router";

import { cn } from "@/lib/utils";

export type Tab = {
  id: string;
  label: string;
  /** A small mark next to the label: a count, «есть изменения». */
  badge?: ReactNode;
  content: ReactNode;
};

/**
 * A page split into tabs instead of one long scroll. The open tab lives in the address
 * (`?tab=`), so a link or a reload opens the same tab; other query parameters stay.
 * Only the open tab is rendered.
 */
export function Tabs({
  tabs,
  label,
  param = "tab",
  beforeTabs,
  afterTabs,
}: {
  tabs: Tab[];
  label: string;
  param?: string;
  beforeTabs?: ReactNode;
  afterTabs?: ReactNode;
}) {
  const [params, setParams] = useSearchParams();
  const id = useId();
  const list = useRef<HTMLDivElement>(null);
  const current = tabs.find((tab) => tab.id === params.get(param)) ?? tabs[0];
  if (!current) return null;
  if (tabs.length === 1 && !beforeTabs && !afterTabs)
    return <>{current.content}</>;

  function open(tab: Tab) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (tab.id === tabs[0]?.id) next.delete(param);
        else next.set(param, tab.id);
        return next;
      },
      { replace: true },
    );
  }

  function onKeyDown(event: KeyboardEvent) {
    const index = tabs.indexOf(current!);
    const moves: Record<string, number> = {
      ArrowRight: index + 1,
      ArrowLeft: index - 1,
      Home: 0,
      End: tabs.length - 1,
    };
    const to = moves[event.key];
    if (to === undefined) return;
    event.preventDefault();
    const tab = tabs[(to + tabs.length) % tabs.length]!;
    open(tab);
    list.current
      ?.querySelector<HTMLButtonElement>(`[data-tab="${tab.id}"]`)
      ?.focus();
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex gap-1 self-start overflow-x-auto rounded-xl bg-ink/5 p-1 max-sm:flex-wrap max-sm:self-stretch">
        {beforeTabs}
        <div
          ref={list}
          role="tablist"
          aria-label={label}
          onKeyDown={onKeyDown}
          className="flex shrink-0 gap-1 max-sm:w-full max-sm:flex-wrap"
        >
          {tabs.map((tab) => {
            const selected = tab === current;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                id={`${id}-${tab.id}`}
                data-tab={tab.id}
                aria-selected={selected}
                aria-controls={`${id}-${tab.id}-panel`}
                tabIndex={selected ? 0 : -1}
                onClick={() => open(tab)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold whitespace-nowrap transition-[background-color,color,box-shadow] duration-150 outline-none select-none focus-visible:ring-3 focus-visible:ring-brand-300",
                  selected
                    ? "bg-white text-ink shadow-sm"
                    : "text-ink-muted hover:bg-white/60 hover:text-ink",
                )}
              >
                {tab.label}
                {tab.badge}
              </button>
            );
          })}
        </div>
        {afterTabs}
      </div>
      <div
        key={current.id}
        role="tabpanel"
        id={`${id}-${current.id}-panel`}
        aria-labelledby={`${id}-${current.id}`}
        className="flex animate-fade-in flex-col gap-6"
      >
        {current.content}
      </div>
    </div>
  );
}

/** A count next to a tab's label. */
export function TabCount({ value }: { value: number }) {
  if (value === 0) return null;
  return (
    <span className="rounded-full bg-ink/10 px-1.5 text-xs leading-5 font-bold text-ink-muted tabular-nums">
      {value}
    </span>
  );
}
