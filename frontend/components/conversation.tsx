"use client";
import { useState } from "react";
import Link from "next/link";
import { toHistory, type ChatTurn, type StreamEvent } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";
import { Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";

interface Turn { question: string; answer: string; sources: string[]; partial?: boolean; error?: string; }

/** The model writes **bold**; show it as bold instead of asterisks. */
const withBold = (text: string) =>
  text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i} className="font-semibold">{part}</strong> : part));

/** What to show while the agent runs each lookup. */
const STEP_TEXT: Record<string, string> = {
  search_transcripts: "Searching what was said…",
  list_action_items: "Checking action items…",
  list_decisions: "Checking decisions…",
  list_risks: "Checking risks…",
  list_meetings: "Looking through your meetings…",
  get_meeting: "Reading one meeting closely…",
};

/** Question-and-answer thread, used for one meeting and for all of them.
    With `aside`, wide screens show the examples and that content in a second column. */
export function Conversation({ ask, examples, placeholder, waitingText, titles, compact, tourId, aside }: {
  ask: (question: string, history: ChatTurn[]) => AsyncGenerator<StreamEvent>;
  examples: string[];
  placeholder: string;
  waitingText: string;
  titles?: Record<string, string>;   // meeting id -> title, for naming sources
  compact?: boolean;
  tourId?: string;
  aside?: React.ReactNode;
}) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);        // from send until the stream ends
  const [waiting, setWaiting] = useState(false);  // from send until the first token

  const [step, setStep] = useState("");           // latest lookup, while waiting

  const updateLast = (fn: (t: Turn) => Turn) =>
    setTurns(prev => prev.map((t, i) => (i === prev.length - 1 ? fn(t) : t)));

  const send = async (q = question) => {
    if (!q.trim() || busy) return;
    const history = toHistory(turns);   // earlier exchanges, so follow-ups make sense
    setTurns(prev => [...prev, { question: q, answer: "", sources: [] }]);
    setQuestion("");
    setBusy(true);
    setWaiting(true);
    setStep("");
    const failed = "The answer didn't come through. Ask again.";
    try {
      for await (const event of ask(q, history)) {
        if (event.type === "sources") {
          updateLast(t => ({ ...t, sources: event.sources ?? [] }));
        } else if (event.type === "partial") {
          updateLast(t => ({ ...t, partial: true }));
        } else if (event.type === "step") {
          setStep(STEP_TEXT[event.tool ?? ""] ?? "");
        } else if (event.type === "token") {
          setWaiting(false);
          updateLast(t => ({ ...t, answer: t.answer + (event.text ?? "") }));
        } else if (event.type === "error") {
          updateLast(t => ({ ...t, error: event.message ?? failed }));
        }
      }
    } catch (e: unknown) {
      updateLast(t => ({ ...t, error: e instanceof Error ? e.message : failed }));
    } finally {
      setBusy(false);
      setWaiting(false);
    }
  };

  const thread = (
    <div className="min-w-0">
      {turns.length > 0 && (
        <div className="mb-8 space-y-9" aria-live="polite" aria-busy={busy}>
          {turns.map((t, i) => {
            const last = i === turns.length - 1;
            return (
              <div key={i}>
                <p className={cn("whitespace-pre-wrap font-bold leading-snug", compact ? "text-lg" : "text-2xl")}>
                  {t.question}
                </p>
                {last && waiting && !t.error && <p className="mt-3 animate-pulse text-muted">{step || waitingText}</p>}
                {t.answer && (
                  <p className={cn("mt-4 max-w-[68ch] whitespace-pre-wrap leading-relaxed", !compact && "text-lg")}>{withBold(t.answer)}</p>
                )}
                {t.answer && t.sources.length > 0 && !(last && busy) && (
                  <p className="mt-3 text-sm text-muted">
                    From{" "}
                    {t.sources.map((id, n) => (
                      <span key={id}>
                        {n > 0 && ", "}
                        <Link href={`/meetings/${id}`} className="link text-ink">{titles?.[id] ?? "a meeting"}</Link>
                      </span>
                    ))}
                  </p>
                )}
                {t.answer && t.partial && !(last && busy) && (
                  <p className="mt-3 max-w-[68ch] text-sm text-muted">This is a long meeting, so the answer comes from the parts closest to your question. It may have missed something.</p>
                )}
                {t.error && <div className="mt-3"><ErrorNote>{t.error}</ErrorNote></div>}
              </div>
            );
          })}
        </div>
      )}

      <div data-tour={tourId}>
        <div className="rounded-2xl shadow-soft">
        <Textarea
          aria-label="Your question"
          placeholder={turns.length ? "Ask a follow-up" : placeholder}
          value={question}
          onChange={e => setQuestion(e.target.value)}
          rows={turns.length || compact ? 2 : aside ? 8 : 3}
          className={aside && !turns.length ? "max-lg:h-32" : undefined}
          onKeyDown={e => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); }
          }}
        />
        </div>
        <div className="mt-6 flex items-center justify-between gap-3">
          {turns.length > 0
            ? <Button variant="quiet" className="-ml-3" onClick={() => setTurns([])} disabled={busy}>Start over</Button>
            : <span />}
          <Button disabled={!question.trim() || busy} loading={busy} onClick={() => send()}>Ask</Button>
        </div>
      </div>

    </div>
  );

  const exampleList = (
          <>
          <p className="mb-3 text-muted">{aside ? "Try one of these" : "Or try one of these"}</p>
          <ul className="space-y-2">
            {examples.map(q => (
              <li key={q}>
                <button onClick={() => send(q)} disabled={busy}
                  className={cn("w-full rounded-2xl px-5 py-3.5 text-left font-semibold leading-snug transition-colors hover:bg-accent-soft disabled:opacity-50", aside ? "bg-paper" : "bg-shade")}>{q}</button>
              </li>
            ))}
          </ul>
          </>
  );

  if (!aside) return <>{thread}{turns.length === 0 && <div className="mt-6">{exampleList}</div>}</>;
  return (
    <div className="gap-14 lg:grid lg:grid-cols-[minmax(0,1fr)_24rem]">
      {thread}
      <aside className={cn("mt-10 self-start rounded-3xl bg-shade p-7 lg:sticky lg:top-24 lg:mt-0", turns.length > 0 && "hidden lg:block")}>
        {exampleList}
        <div className="mt-8">{aside}</div>
      </aside>
    </div>
  );
}
