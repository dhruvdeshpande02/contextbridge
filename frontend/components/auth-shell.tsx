"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { login } from "@/lib/api";
import { auth } from "@/lib/auth";
import { Arches } from "@/components/arches";
import { BridgeLogo } from "@/components/bridge-logo";
import { Button } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";
import { Input } from "@/components/ui/input";

export function AuthShell({ title, submitLabel, busyLabel, newAccount, before, footer }: {
  title: string; submitLabel: string; busyLabel: string; newAccount?: boolean;
  before?: (email: string, password: string) => Promise<unknown>;
  footer: React.ReactNode;
}) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      await before?.(email, password);
      const token = await login(email, password);
      auth.setToken(token.access_token);
      router.push("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "That didn't go through. Try again.");
    } finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen p-3 lg:grid lg:grid-cols-[1.25fr_1fr] lg:p-4">
      <div className="panel relative flex flex-col overflow-hidden rounded-[2rem] lg:rounded-[2.5rem] px-6 pb-10 pt-8 lg:px-14 lg:py-12">
        <Arches animate className="absolute inset-x-0 bottom-0 hidden h-[56%] w-full overflow-visible lg:block" />
        <div className="relative flex items-center gap-2.5">
          <BridgeLogo className="h-10 w-10 text-white" />
          <span className="text-2xl font-bold tracking-[-0.02em]">ContextBridge</span>
        </div>
        <p className="display relative mt-10 max-w-[17ch] text-4xl [text-wrap:balance] lg:mt-14 lg:text-5xl 2xl:text-6xl">Structured memory and clear actions from every meeting.</p>
      </div>

      <div className="flex items-center px-6 py-12 lg:px-16">
        <div className="mx-auto w-full max-w-md">
          <h1 className="display text-4xl">{title}</h1>
          <p className="mt-4 text-lg leading-relaxed text-muted">See what was decided, who owes what, and what nobody picked up.</p>

          <form onSubmit={handleSubmit} className="mt-10 space-y-6">
            <div>
              <label htmlFor="email" className="mb-2 block font-bold">Email</label>
              <Input id="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required />
            </div>
            <div>
              <label htmlFor="password" className="mb-2 block font-bold">Password</label>
              <Input id="password" type="password" autoComplete={newAccount ? "new-password" : "current-password"}
                value={password} onChange={e => setPassword(e.target.value)} required />
            </div>
            {error && <ErrorNote>{error}</ErrorNote>}
            <Button type="submit" loading={loading} className="w-full py-[1.1rem] text-lg">{loading ? busyLabel : submitLabel}</Button>
          </form>
          <p className="mt-9 text-muted">{footer}</p>
        </div>
      </div>
    </div>
  );
}
