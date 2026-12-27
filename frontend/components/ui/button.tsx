"use client";
import { cn } from "@/lib/utils";
import { ButtonHTMLAttributes, forwardRef } from "react";

type Variant = "primary" | "secondary" | "quiet";

/** Shared look, so links that act as buttons match real buttons. */
export const buttonClass = (variant: Variant = "primary", className?: string) =>
  cn(
    "inline-flex items-center justify-center gap-2 rounded-full px-6 py-3.5 text-base font-bold leading-none transition-colors disabled:cursor-not-allowed",
    variant === "primary"   && "btn-primary bg-accent text-white hover:bg-accent-hover disabled:bg-rule disabled:text-muted",
    variant === "secondary" && "bg-paper text-ink ring-1 ring-inset ring-rule hover:bg-shade",
    variant === "quiet"     && "px-4 underline-offset-4 hover:underline disabled:opacity-50",
    className
  );

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  loading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, loading, children, disabled, ...props }, ref) => (
    <button ref={ref} disabled={disabled || loading} className={buttonClass(variant, className)} {...props}>
      {loading && <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" />}
      {children}
    </button>
  )
);
Button.displayName = "Button";
