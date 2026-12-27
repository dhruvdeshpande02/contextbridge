"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Files, Calendar, MessageCircleQuestionMark, Ellipsis } from "lucide-react";
import { auth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { BridgeLogo } from "@/components/brain-illustration";
import { Button } from "@/components/ui/button";
import { useWalkthrough } from "@/components/walkthrough/walkthrough-context";

const NAV_ITEMS = [
  { href: "/dashboard", match: ["/dashboard", "/meetings"], label: "Meetings", tourId: "nav-meetings", icon: Files },
  { href: "/calendar",  match: ["/calendar"],               label: "Calendar", tourId: "nav-calendar", icon: Calendar },
  { href: "/query",     match: ["/query"],                  label: "Ask AI",   tourId: "nav-ask-ai",   icon: MessageCircleQuestionMark },
] as const;

function LogoutModal({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onCancel(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center px-5">
      <div className="absolute inset-0 bg-ink/55" onClick={onCancel} />
      <div role="dialog" aria-modal="true" aria-labelledby="logout-title" className="card relative w-full max-w-sm animate-open p-8">
        <p id="logout-title" className="display text-4xl">Log out?</p>
        <p className="mt-4 text-muted">You&apos;ll need your email and password to get back in.</p>
        <div className="mt-7 flex justify-end gap-4">
          <Button variant="quiet" onClick={onCancel} autoFocus>Cancel</Button>
          <Button onClick={onConfirm}>Log out</Button>
        </div>
      </div>
    </div>
  );
}

export function SiteNav() {
  const router = useRouter();
  const path   = usePathname();
  const queryClient = useQueryClient();
  const [showLogout, setShowLogout] = useState(false);
  const [showMore, setShowMore] = useState(false);
  const { start } = useWalkthrough();

  const confirmLogout = () => {
    auth.clearToken();
    queryClient.clear();   // don't show the next person this account's meetings
    router.push("/login");
  };
  const isActive = (match: readonly string[]) => match.some(m => path.startsWith(m));
  const quiet = "px-3 py-2 font-semibold text-muted hover:text-ink";

  return (
    <>
      {showLogout && <LogoutModal onConfirm={confirmLogout} onCancel={() => setShowLogout(false)} />}

      <header className="fixed inset-x-0 top-0 z-50 bg-paper">
        <div className="mx-auto flex h-16 max-w-[88rem] items-stretch justify-between px-5 md:px-[4.5rem]">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <BridgeLogo className="h-9 w-9 text-panel" />
            <span className="text-xl font-bold tracking-[-0.02em]">ContextBridge</span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {NAV_ITEMS.map(({ href, match, label, tourId }) => {
              const active = isActive(match);
              return (
                <Link key={href} href={href} data-tour={tourId} aria-current={active ? "page" : undefined}
                  className={cn("rounded-full px-5 py-2.5 font-bold leading-none", active ? "bg-accent-soft text-ink" : "text-muted hover:text-ink")}>{label}</Link>
              );
            })}
          </nav>

          <div className="hidden items-center text-[0.95rem] md:flex">
            <button onClick={start} className={quiet}>Help</button>
            <button onClick={() => setShowLogout(true)} className={cn(quiet, "-mr-3")}>Log out</button>
          </div>

          <div className="relative flex items-center md:hidden">
            <button onClick={() => setShowMore(v => !v)} aria-label="More options" aria-expanded={showMore} className="-mr-2.5 flex h-11 w-11 items-center justify-center">
              <Ellipsis className="h-6 w-6" />
            </button>
            {showMore && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setShowMore(false)} />
                <div className="card absolute right-0 top-full z-50 w-44 animate-open py-2">
                  <button onClick={() => { setShowMore(false); start(); }} className="block w-full px-5 py-3 text-left font-bold">Help</button>
                  <button onClick={() => { setShowMore(false); setShowLogout(true); }} className="block w-full px-5 py-3 text-left font-bold">Log out</button>
                </div>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Phone tab bar */}
      <nav className="fixed inset-x-0 bottom-0 z-50 flex border-t border-rule bg-paper pb-[env(safe-area-inset-bottom)] md:hidden">
        {NAV_ITEMS.map(({ href, match, label, tourId, icon: Icon }) => {
          const active = isActive(match);
          return (
            <Link key={href} href={href} data-tour={tourId} aria-current={active ? "page" : undefined}
              className={cn("flex flex-1 flex-col items-center gap-0.5 py-2", active ? "text-ink" : "text-muted")}>
              <span className={cn("rounded-full px-4 py-1", active && "bg-accent-soft")}><Icon className="h-5 w-5" /></span>
              <span className="text-xs font-bold">{label}</span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}
