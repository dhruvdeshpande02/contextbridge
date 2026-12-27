"use client";
import { useEffect, useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { auth } from "@/lib/auth";
import { getCalendar, getUndatedActions, reprocessDates, type CalendarEvent, type CalendarEventType, type ActionItem } from "@/lib/api";
import { formatLongDay } from "@/lib/dates";
import { cn } from "@/lib/utils";
import { PageShell } from "@/components/page-shell";
import { Button, buttonClass } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";

// ── Event types ────────────────────────────────────────────────────────────
// Told apart by fill and outline as well as colour, so they still read apart
// for colour-blind people. Deadlines get the green: they're what you look for.

const TYPES: Record<CalendarEventType, { label: string; plural: string; chip: string }> = {
  action:   { label: "Action due", plural: "Actions due", chip: "bg-accent text-white" },
  meeting:  { label: "Meeting",    plural: "Meetings",    chip: "bg-ink text-white" },
  decision: { label: "Decision",   plural: "Decisions",   chip: "bg-paper text-ink ring-1 ring-inset ring-field" },
  gap:      { label: "Gap",        plural: "Gaps",        chip: "bg-danger-soft text-danger ring-1 ring-inset ring-danger/25" },
};
const TYPE_ORDER = Object.keys(TYPES) as CalendarEventType[];

// ── Date helpers ───────────────────────────────────────────────────────────

const pad = (n: number) => String(n).padStart(2, "0");
const isoDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const daysInMonth = (year: number, month: number) => new Date(year, month + 1, 0).getDate();
const firstDayOfWeek = (year: number, month: number) => (new Date(year, month, 1).getDay() + 6) % 7; // Mon=0 … Sun=6

const MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"];
const DAYS   = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];

// ── Parts ──────────────────────────────────────────────────────────────────

function detail(ev: CalendarEvent) {
  if (ev.type === "action" && ev.meta.assignee) return String(ev.meta.assignee);
  if (ev.type === "decision" && ev.meta.owner) return `Owner: ${ev.meta.owner}`;
  if (ev.type === "gap" && ev.meta.risk_level) return `${ev.meta.risk_level} risk`;
  return "";
}

function DayDetail({ date, events }: { date: string; events: CalendarEvent[] }) {
  return (
    <section className="mt-14" aria-live="polite">
      <h2 className="display mb-5 text-3xl md:text-4xl">{formatLongDay(date)}</h2>
      {events.length === 0 ? <p className="border-t border-rule pt-4 text-muted">Nothing on this day.</p> : (
        <ul className="border-t border-rule">
          {events.map(ev => (
            <li key={`${ev.type}-${ev.id}`} className="border-b border-rule">
              <Link href={`/meetings/${ev.meeting_id}`}
                className="-mx-3 rounded-2xl grid gap-x-6 gap-y-1.5 px-3 py-4 transition-colors hover:bg-shade sm:grid-cols-[6.5rem_1fr]">
                <span><span className={cn(" rounded-full px-2.5 py-1 text-xs font-bold", TYPES[ev.type].chip)}>{TYPES[ev.type].label}</span></span>
                <span>
                  <span className="block leading-relaxed">{ev.title}</span>
                  <span className="block text-sm text-muted">
                    {ev.type !== "meeting" && <>From {ev.meeting_title}</>}
                    {detail(ev) && <span className="ml-3 inline-block first-letter:uppercase">{detail(ev)}</span>}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function UndatedActions({ actions }: { actions: ActionItem[] }) {
  if (actions.length === 0) return null;
  return (
    <details className="mt-14 rounded-3xl bg-shade px-6 md:px-8">
      <summary className="cursor-pointer py-5 text-lg font-bold">
        {actions.length} action {actions.length === 1 ? "item has" : "items have"} no deadline
      </summary>
      <p className="mb-2 max-w-xl text-sm text-muted">No date was mentioned for these, so they can&apos;t be placed on the calendar.</p>
      <ul className="pb-3">
        {actions.map(a => (
          <li key={a.id}>
            <Link href={`/meetings/${a.meeting_id}`}
              className="-mx-3 rounded-2xl grid gap-x-6 px-3 py-2.5 transition-colors hover:bg-shade sm:grid-cols-[6.5rem_1fr]">
              <span className={a.assignee ? "font-semibold" : "text-muted"}>{a.assignee ?? "Unassigned"}</span>
              <span>{a.text}</span>
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function CalendarPage() {
  const router = useRouter();
  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const today = new Date();
  const todayStr = isoDate(today);
  const [year,  setYear]  = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth());
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [reprocessing, setReprocessing] = useState(false);
  const [reprocessMsg, setReprocessMsg] = useState("");
  const [undatedActions, setUndatedActions] = useState<ActionItem[]>([]);

  useEffect(() => {
    let stale = false;   // ignore a slow reply for a month we've already left
    setLoading(true);
    setLoadError(false);
    setSelectedDay(null);
    getCalendar(isoDate(new Date(year, month, 1)), isoDate(new Date(year, month + 1, 0)))
      .then(r => { if (!stale) setEvents(r.events); })
      .catch(() => { if (!stale) { setEvents([]); setLoadError(true); } })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [year, month]);

  useEffect(() => { getUndatedActions().then(setUndatedActions).catch(() => {}); }, []);

  const eventsByDay = useMemo(() => {
    const map: Record<string, CalendarEvent[]> = {};
    const sorted = [...events].sort((a, b) => TYPE_ORDER.indexOf(a.type) - TYPE_ORDER.indexOf(b.type));
    for (const ev of sorted) (map[ev.date] ??= []).push(ev);
    return map;
  }, [events]);

  const goTo = (offset: number) => {
    const d = new Date(year, month + offset, 1);
    setYear(d.getFullYear());
    setMonth(d.getMonth());
  };

  const firstDay  = firstDayOfWeek(year, month);
  const totalDays = daysInMonth(year, month);
  const cells     = Math.ceil((firstDay + totalDays) / 7) * 7;
  const isThisMonth = year === today.getFullYear() && month === today.getMonth();

  const handleReprocess = async () => {
    setReprocessing(true);
    setReprocessMsg("");
    try {
      const { queued } = await reprocessDates();
      setReprocessMsg(queued === 0
        ? "Every meeting already has a date."
        : `Looking again at ${queued} ${queued === 1 ? "meeting" : "meetings"}. Refresh in about 30 seconds.`);
    } catch {
      setReprocessMsg("That didn't start. Try again in a minute.");
    } finally {
      setReprocessing(false);
    }
  };

  const iconButton = buttonClass("primary", "h-12 w-12 px-0 py-0");

  return (
    <PageShell title={<>{MONTHS[month]} <span className="whitespace-nowrap">{year}</span></>}
        action={
          <div className="flex items-center gap-3">
            {!isThisMonth && <Button variant="quiet" onClick={() => { setYear(today.getFullYear()); setMonth(today.getMonth()); }}>Today</Button>}
            <button className={iconButton} onClick={() => goTo(-1)} aria-label="Previous month"><ChevronLeft className="h-5 w-5" /></button>
            <button className={iconButton} onClick={() => goTo(1)} aria-label="Next month"><ChevronRight className="h-5 w-5" /></button>
          </div>
        }>

      {/* Key, with this month's counts */}
      <ul className="mb-6 flex flex-wrap gap-x-7 gap-y-2 font-semibold" data-tour="calendar-legend">
        {TYPE_ORDER.map(type => {
          const n = events.filter(ev => ev.type === type).length;
          return (
            <li key={type} className="flex items-center gap-2">
              <span className={cn("h-3.5 w-3.5 rounded-full", TYPES[type].chip)} aria-hidden />
              <span>{TYPES[type].plural}</span>
              {!loading && <span className="tabular-nums text-muted">{n}</span>}
            </li>
          );
        })}
      </ul>

      {loadError && <div className="mb-4"><ErrorNote>This month couldn&apos;t be loaded. Refresh the page to try again.</ErrorNote></div>}

      <div className="card overflow-hidden">
        <div className="grid grid-cols-7 border-b border-rule text-muted">
          {DAYS.map(d => <div key={d} className="px-1 py-3 text-center text-sm font-bold sm:px-3 sm:text-left">{d}</div>)}
        </div>
        <div className="grid grid-cols-7">
          {Array.from({ length: cells }, (_, i) => {
            const dayNum = i - firstDay + 1;
            const edge = cn(i < cells - 7 && "border-b", i % 7 < 6 && "border-r", "border-rule");
            if (dayNum < 1 || dayNum > totalDays) return <div key={i} className={cn(edge, "bg-shade/60")} />;

            const dayStr = `${year}-${pad(month + 1)}-${pad(dayNum)}`;
            const dayEvs = eventsByDay[dayStr] ?? [];
            const selected = dayStr === selectedDay;
            return (
              <button key={i} onClick={() => setSelectedDay(selected ? null : dayStr)} aria-pressed={selected}
                aria-label={`${formatLongDay(dayStr)}, ${dayEvs.length} ${dayEvs.length === 1 ? "item" : "items"}`}
                className={cn(edge, "flex min-h-16 flex-col items-stretch gap-1 p-1 text-left align-top transition-colors focus-visible:-outline-offset-2 sm:min-h-28 sm:p-2",
                  selected ? "bg-accent-soft" : "hover:bg-shade")}>
                <span className={cn("self-center text-base font-bold tabular-nums sm:self-start sm:px-1 sm:text-lg",
                  dayStr === todayStr ? "rounded-full bg-panel px-2 text-white" : "text-ink")}>{dayNum}</span>
                {loading && i % 5 === 0 && <span className="skeleton h-4" />}

                {/* Phones: a mark per item. Wider: the item itself. */}
                <span className="flex flex-wrap justify-center gap-1 sm:hidden">
                  {dayEvs.slice(0, 4).map(ev => <span key={`${ev.type}-${ev.id}`} className={cn("h-2 w-2 rounded-full", TYPES[ev.type].chip)} />)}
                </span>
                {dayEvs.slice(0, 3).map(ev => (
                  <span key={`${ev.type}-${ev.id}`} title={ev.title}
                    className={cn("hidden truncate rounded-md px-1.5 py-0.5 text-xs font-medium sm:block", TYPES[ev.type].chip)}>{ev.title}</span>
                ))}
                {dayEvs.length > 3 && <span className="hidden px-1 text-xs text-muted sm:block">{dayEvs.length - 3} more</span>}
              </button>
            );
          })}
        </div>
      </div>

      {!loading && !loadError && events.length === 0 && (
        <p className="mt-6 max-w-xl text-muted">
          Nothing falls in {MONTHS[month]}. <Link href="/meetings/upload" className="link text-ink">Upload a meeting</Link> with its date set, and its deadlines appear here.
        </p>
      )}

      {selectedDay && <DayDetail date={selectedDay} events={eventsByDay[selectedDay] ?? []} />}

      <UndatedActions actions={undatedActions} />

      <div className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
        <span>Is a meeting missing from here?</span>
        <button onClick={handleReprocess} disabled={reprocessing} className="link font-medium text-ink disabled:opacity-50">
          {reprocessing ? "Starting…" : "Look for missing meeting dates"}
        </button>
        {reprocessMsg && <span role="status">{reprocessMsg}</span>}
      </div>
    </PageShell>
  );
}
