"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { streamQueryMeetings, toHistory } from "@/lib/api";
import { auth } from "@/lib/auth";
import { Sidebar } from "@/components/sidebar";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";

const EXAMPLES = [
  "What keeps getting deferred?",
  "Who has the most open action items?",
  "What risks were raised but never resolved?",
  "What decisions were made about the roadmap?",
];

interface Turn { question: string; answer: string; sources: string[] | null; error?: string; }

export default function QueryPage() {
  const router = useRouter();
  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const [question, setQuestion] = useState("");
  const [turns,    setTurns]    = useState<Turn[]>([]);
  const [busy,     setBusy]     = useState(false);   // send -> stream end
  const [waiting,  setWaiting]  = useState(false);   // send -> first token

  const updateLast = (fn: (t: Turn) => Turn) =>
    setTurns(prev => prev.map((t, i) => (i === prev.length - 1 ? fn(t) : t)));

  const run = async (q = question) => {
    if (!q.trim() || busy) return;
    const history = toHistory(turns);   // earlier exchanges, so follow-ups make sense
    setTurns(prev => [...prev, { question: q, answer: "", sources: null }]);
    setQuestion("");
    setBusy(true);
    setWaiting(true);
    try {
      for await (const event of streamQueryMeetings(q, history)) {
        if (event.type === "sources") {
          updateLast(t => ({ ...t, sources: event.sources ?? [] }));
        } else if (event.type === "token") {
          setWaiting(false);
          updateLast(t => ({ ...t, answer: t.answer + (event.text ?? "") }));
        } else if (event.type === "error") {
          updateLast(t => ({ ...t, error: event.message ?? "Query failed" }));
        }
      }
    } catch (e: unknown) {
      updateLast(t => ({ ...t, error: e instanceof Error ? e.message : "Query failed" }));
    } finally {
      setBusy(false);
      setWaiting(false);
    }
  };

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 px-4 pt-20 pb-24 md:ml-44 md:px-0 md:pl-16 md:pr-10 md:pt-10 md:pb-12">

        <div className="mb-8">
          <h1 className="text-xl font-semibold text-ink tracking-tight">Ask AI</h1>
          <p className="text-sm text-muted mt-0.5">Query across all your processed meetings. Follow-up questions keep the context.</p>
        </div>

        {/* Example chips (only before the conversation starts) */}
        {turns.length === 0 && (
          <div className="mb-4 flex flex-wrap gap-2">
            {EXAMPLES.map(q => (
              <button key={q}
                onClick={() => setQuestion(q)}
                className="px-3 py-1.5 rounded-lg text-xs transition-all"
                style={{
                  border: question === q ? "1px solid rgba(79,126,248,0.4)" : "1px solid rgba(255,255,255,0.06)",
                  background: question === q ? "rgba(79,126,248,0.08)" : "rgba(22,27,39,0.6)",
                  color: question === q ? "#6b96fa" : "#5a6070",
                }}
              >{q}</button>
            ))}
          </div>
        )}

        {/* Conversation */}
        {turns.length > 0 && (
          <div className="mb-4 space-y-5">
            {turns.map((t, i) => {
              const last = i === turns.length - 1;
              return (
                <div key={i} className="space-y-2 animate-slide-up">
                  <div className="flex justify-end">
                    <p className="max-w-[85%] rounded-xl px-4 py-2.5 text-sm text-ink whitespace-pre-wrap"
                      style={{ background: "rgba(79,126,248,0.10)", border: "1px solid rgba(79,126,248,0.2)" }}>
                      {t.question}
                    </p>
                  </div>
                  {last && waiting ? (
                    <div className="flex items-center gap-3 py-2">
                      <div className="flex gap-1">
                        {[0,1,2].map(n => (
                          <span key={n} className="h-1.5 w-1.5 rounded-full bg-[#4f7ef8] animate-pulse"
                            style={{ animationDelay: `${n*0.15}s` }} />
                        ))}
                      </div>
                      <p className="text-sm text-muted">Reading your meetings…</p>
                    </div>
                  ) : (t.answer || !t.error) && (
                    <div className="rounded-xl p-5"
                      style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)" }}>
                      <p className="text-sm leading-relaxed text-ink whitespace-pre-wrap">
                        {t.answer}
                        {last && busy && <span className="inline-block w-1.5 h-4 ml-0.5 align-middle animate-pulse" style={{ background: "#4f7ef8" }} />}
                      </p>
                    </div>
                  )}
                  {t.sources && t.sources.length > 0 && t.answer && (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wider text-muted">Sources</span>
                      {t.sources.map(id => (
                        <Link key={id} href={`/meetings/${id}`}>
                          <span className="rounded-lg px-3 py-1 text-xs font-mono cursor-pointer transition-all"
                            style={{ background: "rgba(79,126,248,0.06)", border: "1px solid rgba(79,126,248,0.15)", color: "#6b96fa" }}>
                            #{id.slice(0, 8)}
                          </span>
                        </Link>
                      ))}
                    </div>
                  )}
                  {t.error && (
                    <p className="rounded-lg px-4 py-3 text-sm text-red-400"
                      style={{ background: "rgba(248,113,113,0.06)", border: "1px solid rgba(248,113,113,0.15)" }}>
                      {t.error}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* Question box */}
        <div className="rounded-xl p-4" data-tour="query-textarea"
          style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)" }}>
          <Textarea
            placeholder={turns.length ? "Ask a follow-up…" : "What would you like to know about your meetings?"}
            value={question}
            onChange={e => setQuestion(e.target.value)}
            rows={turns.length ? 2 : 4}
            className="text-sm mb-4 bg-transparent border-none focus:ring-0 resize-none text-ink placeholder:text-muted w-full"
            onKeyDown={e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(); }}
          />
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="text-xs text-muted">Ctrl + Enter</span>
              {turns.length > 0 && (
                <button onClick={() => setTurns([])} disabled={busy}
                  className="text-xs text-muted hover:text-ink transition-colors disabled:opacity-40">
                  New conversation
                </button>
              )}
            </div>
            <Button disabled={!question.trim() || busy} loading={waiting} onClick={() => run()}>
              {waiting ? "Searching…" : "Ask AI"}
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
