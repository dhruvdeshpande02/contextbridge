import { cn } from "@/lib/utils";
import { dayParts } from "@/lib/dates";

/** A day set large, like a tear-off calendar. */
export function DateBlock({ date, due, className }: { date: string | null; due?: boolean; className?: string }) {
  const parts = date ? dayParts(date) : null;
  return (
    <span className={cn("flex w-[4.75rem] flex-shrink-0 flex-col items-center justify-center gap-1 self-center rounded-2xl py-4 text-center",
      !parts ? "bg-shade text-muted" : due ? "bg-accent-soft" : "bg-shade", className)}>
      {parts ? (
        <>
          <span className="display text-3xl tabular-nums">{parts.day}</span>
          <span className="text-sm font-semibold leading-none text-muted">{parts.month}</span>
        </>
      ) : <span className="px-2 text-sm font-semibold leading-tight">No date</span>}
    </span>
  );
}
