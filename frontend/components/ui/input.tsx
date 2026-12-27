import { cn } from "@/lib/utils";
import { forwardRef, InputHTMLAttributes } from "react";

const base =
  "w-full rounded-2xl border border-field bg-paper px-4 py-3.5 text-base text-ink placeholder:text-muted/80 focus:outline-none focus:border-panel focus:ring-4 focus:ring-accent/35";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input ref={ref} className={cn(base, className)} {...props} />
  )
);
Input.displayName = "Input";

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => (
    <textarea ref={ref} className={cn(base, "block resize-none leading-relaxed", className)} {...props} />
  )
);
Textarea.displayName = "Textarea";
