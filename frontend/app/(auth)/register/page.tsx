"use client";
import Link from "next/link";
import { register } from "@/lib/api";
import { AuthShell } from "@/components/auth-shell";

export default function RegisterPage() {
  return (
    <AuthShell title="Create an account" submitLabel="Create account" busyLabel="Creating account…" newAccount before={register}
      footer={<>Already have an account? <Link href="/login" className="link font-semibold text-ink">Log in</Link></>} />
  );
}
