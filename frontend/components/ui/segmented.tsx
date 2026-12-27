"use client";
import { cn } from "@/lib/utils";

/** Switch between two views of the same thing. */
export function Segmented<T extends string>({ value, options, onChange, label, className }: {
  value: T; options: readonly { value: T; label: string }[]; onChange: (v: T) => void; label: string; className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn("inline-flex rounded-full bg-shade p-1", className)}>
      {options.map(o => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}
          className={cn("flex-1 whitespace-nowrap rounded-full px-5 py-2.5 text-sm font-bold transition-colors",
            value === o.value ? "bg-paper text-ink shadow-soft" : "text-muted hover:text-ink")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
