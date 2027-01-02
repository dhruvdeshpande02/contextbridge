"use client";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

const LONGER_AFTER = 20;    // seconds
const UNUSUAL_AFTER = 180;  // the longest transcript allowed takes about two minutes

function message(seconds: number) {
  if (seconds >= UNUSUAL_AFTER) return {
    title: "This is taking longer than usual",
    body: "You can leave this page and come back later. Your transcript is saved.",
  };
  if (seconds >= LONGER_AFTER) return {
    title: "Taking a little longer to get this right",
    body: "Longer meetings are read in smaller parts and then checked for repeats, so that less is missed.",
  };
  return {
    title: "Reading your transcript",
    body: "Looking for decisions, tasks and loose ends. They'll appear here as soon as they're ready.",
  };
}

// Width of each line of the drawn transcript; a short first line is a speaker's name.
const LINES = ["w-16", "w-full", "w-4/5", "w-20", "w-11/12", "w-14", "w-full", "w-3/5"];
const RESULTS = ["Decisions", "Action items", "Gaps"];

/** Shown from upload until the meeting is ready. Counts from when it appears. */
export function ReadingProgress() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  const { title, body } = message(seconds);

  return (
    <div>
      <div role="status" className="min-h-[9rem] md:min-h-[8rem]">
        <div key={title} className="animate-open">
          <h2 className="display text-3xl md:text-5xl">{title}</h2>
          <p className="mt-4 max-w-xl text-lg leading-relaxed text-muted">{body}</p>
        </div>
      </div>

      <div aria-hidden className="mt-8 grid gap-6 md:grid-cols-2">
        <div className="card p-7">
          <div className="flex items-center justify-between font-bold">
            <span className="flex items-center gap-2.5">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-accent" />Transcript
            </span>
            <span className="tabular-nums text-muted">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>
          </div>
          <div className="mt-6 space-y-3.5">
            {LINES.map((width, i) => (
              <div key={i} className={cn("h-2.5 animate-read rounded-full bg-rule", width)} style={{ animationDelay: `${i * 0.35}s` }} />
            ))}
          </div>
        </div>

        <div className="space-y-4">
          {RESULTS.map((name, i) => (
            <div key={name} className="rounded-3xl bg-shade px-6 py-5">
              <p className="font-bold text-muted">{name}</p>
              <div className="mt-3 h-2.5 w-4/5 animate-pulse rounded-full bg-rule" style={{ animationDelay: `${i * 0.3}s` }} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
