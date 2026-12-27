"use client";
import Link from "next/link";
import { AuthShell } from "@/components/auth-shell";

export default function LoginPage() {
  return (
    <AuthShell title="Log in" submitLabel="Log in" busyLabel="Logging in…"
      footer={<>New here? <Link href="/register" className="link font-semibold text-ink">Create an account</Link></>} />
  );
}
