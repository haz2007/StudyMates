import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

export const fieldClasses =
  "h-11 w-full min-w-0 rounded-xl border border-ink/15 bg-white px-3 text-base text-ink outline-none transition-colors placeholder:text-ink-muted/60 focus-visible:border-brand-500 focus-visible:ring-3 focus-visible:ring-brand-300/50 disabled:cursor-not-allowed disabled:opacity-60 aria-invalid:border-red-600 aria-invalid:ring-red-600/20 sm:text-sm";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      data-slot="input"
      className={cn(fieldClasses, className)}
      {...props}
    />
  );
}

export function Select({ className, ...props }: ComponentProps<"select">) {
  return (
    <select
      data-slot="select"
      className={cn(fieldClasses, "pr-8", className)}
      {...props}
    />
  );
}
