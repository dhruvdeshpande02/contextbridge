"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useWalkthrough } from "./walkthrough-context";

interface Rect { top: number; left: number; width: number; height: number }

const PAD = 8;
const GAP = 16;

export function WalkthroughOverlay() {
  const { active, stepIndex, steps, next, prev, skip } = useWalkthrough();
  const pathname = usePathname();
  const step = steps[stepIndex];
  const isLast = stepIndex === steps.length - 1;

  const [rect, setRect] = useState<Rect | null>(null);
  const [ready, setReady] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);

  // Locate the target element for the current step (polling handles async route/mount timing).
  // The same data-tour id can exist twice at once — a desktop sidebar link and a
  // mobile bottom-tab link — since one is always display:none depending on viewport.
  // Picking the one with a non-zero rect finds whichever is actually rendered.
  useEffect(() => {
    if (!active || !step) { setReady(false); setRect(null); return; }
    setReady(false);
    setRect(null);

    if (!step.selector) { setReady(true); return; }
    if (pathname !== step.path) return;

    const findVisible = (): HTMLElement | null => {
      const candidates = Array.from(document.querySelectorAll<HTMLElement>(step.selector!));
      return candidates.find(c => {
        const r = c.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      }) ?? null;
    };

    let cancelled = false;
    let attempts = 0;
    const tryFind = () => {
      if (cancelled) return;
      const el = findVisible();
      if (el) {
        el.scrollIntoView({ block: "center", inline: "nearest", behavior: "auto" });
        requestAnimationFrame(() => {
          if (cancelled) return;
          const r = el.getBoundingClientRect();
          setRect({ top: r.top, left: r.left, width: r.width, height: r.height });
          setReady(true);
        });
      } else if (attempts++ < 40) {
        setTimeout(tryFind, 50);
      } else {
        setReady(true);
      }
    };
    tryFind();

    const onReflow = () => {
      const el = findVisible();
      if (el) {
        const { top, left, width, height } = el.getBoundingClientRect();
        setRect(old => old && old.top === top && old.left === left && old.width === width && old.height === height
          ? old : { top, left, width, height });
      }
    };
    // Data and fonts arriving can move the target without a resize or scroll,
    // so keep following it while the step is open.
    const follow = step.selector ? setInterval(onReflow, 250) : undefined;
    window.addEventListener("resize", onReflow);
    window.addEventListener("scroll", onReflow, true);
    return () => {
      cancelled = true;
      clearInterval(follow);
      window.removeEventListener("resize", onReflow);
      window.removeEventListener("scroll", onReflow, true);
    };
  }, [active, step, pathname]);

  // Position the tooltip relative to the target (or centered), clamped to the viewport.
  useLayoutEffect(() => {
    if (!ready || !active) { setPos(null); return; }
    const el = tooltipRef.current;
    if (!el) return;
    const tw = el.offsetWidth;
    const th = el.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    let top: number, left: number;
    if (!rect) {
      top = (vh - th) / 2;
      left = (vw - tw) / 2;
    } else {
      // Side placements (left/right) assume a desktop-width neighbor column.
      // On a narrow viewport there's often no room for that, so fall back to
      // whichever vertical direction (above/below the target) has more space.
      let placement = step.placement as "top" | "bottom" | "left" | "right";
      const fitsLeft  = rect.left >= tw + GAP;
      const fitsRight = vw - (rect.left + rect.width) >= tw + GAP;
      if ((placement === "left" && !fitsLeft) || (placement === "right" && !fitsRight)) {
        const spaceBelow = vh - (rect.top + rect.height);
        const spaceAbove = rect.top;
        placement = spaceBelow >= spaceAbove ? "bottom" : "top";
      }
      // e.g. the phone tab bar, which sits at the very bottom of the screen
      if (placement === "bottom" && vh - (rect.top + rect.height) < th + GAP * 2) placement = "top";

      switch (placement) {
        case "right":
          top = rect.top + rect.height / 2 - th / 2;
          left = rect.left + rect.width + GAP;
          break;
        case "left":
          top = rect.top + rect.height / 2 - th / 2;
          left = rect.left - tw - GAP;
          break;
        case "top":
          top = rect.top - th - GAP;
          left = rect.left + rect.width / 2 - tw / 2;
          break;
        case "bottom":
        default:
          top = rect.top + rect.height + GAP;
          left = rect.left + rect.width / 2 - tw / 2;
      }
    }

    top = Math.min(Math.max(top, GAP), vh - th - GAP);
    left = Math.min(Math.max(left, GAP), vw - tw - GAP);
    setPos({ top, left });
  }, [ready, rect, step, active, stepIndex]);

  // Keyboard navigation.
  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") skip();
      if (e.key === "ArrowRight" || (e.key === "Enter" && !(e.target instanceof HTMLButtonElement))) (isLast ? skip() : next());
      if (e.key === "ArrowLeft") prev();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, next, prev, skip, isLast]);

  if (!active || !step) return null;

  return (
    <div className="fixed inset-0 z-[200]">
      {rect ? (
        <div
          className="absolute rounded-2xl pointer-events-none transition-all duration-300 ease-out"
          style={{
            top: rect.top - PAD,
            left: rect.left - PAD,
            width: rect.width + PAD * 2,
            height: rect.height + PAD * 2,
            boxShadow: "0 0 0 3px #ffffff, 0 0 0 9999px rgba(24,33,31,0.55)",
          }}
        />
      ) : (
        <div className="absolute inset-0 bg-ink/55" />
      )}

      <div
        ref={tooltipRef}
        role="dialog"
        aria-label={step.title}
        className="absolute w-[calc(100vw-32px)] max-w-md animate-open"
        style={{ top: pos?.top ?? -9999, left: pos?.left ?? -9999, visibility: pos ? "visible" : "hidden" }}
      >
       <div className="card p-7">
        <h3 className="display mb-3 text-3xl">{step.title}</h3>
        <p className="mb-7 leading-relaxed text-muted">{step.body}</p>

        <div className="flex items-center justify-between gap-4">
          <span className="text-sm tabular-nums">{stepIndex + 1} of {steps.length}</span>
          <div className="flex gap-2">
            {!isLast && <Button variant="quiet" onClick={skip}>Skip</Button>}
            {stepIndex > 0 && <Button variant="quiet" onClick={prev}>Back</Button>}
            <Button onClick={isLast ? skip : next}>{isLast ? "Finish" : "Next"}</Button>
          </div>
        </div>
       </div>
      </div>
    </div>
  );
}
