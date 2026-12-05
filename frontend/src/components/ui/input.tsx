import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

export const fieldClasses =
  "h-11 w-full min-w-0 rounded-xl border border-ink/15 bg-white px-3 text-base text-ink outline-none transition-[border-color,box-shadow] duration-150 placeholder:text-ink-muted/60 hover:border-ink/25 focus:border-brand-500 focus:ring-3 focus:ring-brand-300/40 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60 aria-invalid:border-red-600 aria-invalid:ring-red-600/20 sm:text-sm";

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
      // sm-select: a chevron of our own instead of the browser's arrow (index.css).
      className={cn(fieldClasses, "sm-select cursor-pointer pr-9", className)}
      {...props}
    />
  );
}
