"use client";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { auth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { hasTourCompleted, useWalkthrough } from "./walkthrough-context";

export function WelcomeGate() {
  const { active, start, skip } = useWalkthrough();
  const pathname = usePathname();
  const [show, setShow] = useState(false);

  useEffect(() => {
    if (pathname === "/dashboard" && auth.isLoggedIn() && !hasTourCompleted()) {
      setShow(true);
    }
  }, [pathname]);

  if (!show || active) return null;

  const dismiss = () => { setShow(false); skip(); };

  return (
    <div className="fixed inset-0 z-[190] flex items-center justify-center px-4">
      <div className="absolute inset-0 bg-ink/55" onClick={dismiss} />
      <div role="dialog" aria-modal="true" aria-labelledby="welcome-title"
        className="card relative w-full max-w-md animate-open p-8">
        <h2 id="welcome-title" className="display text-4xl">Take a one-minute tour?</h2>
        <p className="mt-4 leading-relaxed text-muted">
          See how to upload a transcript, what you get back, and how to ask questions about it.
        </p>
        <div className="mt-7 flex justify-end gap-4">
          <Button variant="quiet" onClick={dismiss}>Not now</Button>
          <Button onClick={() => { setShow(false); start(); }}>Start the tour</Button>
        </div>
      </div>
    </div>
  );
}
