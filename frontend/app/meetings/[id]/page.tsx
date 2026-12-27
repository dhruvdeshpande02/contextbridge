"use client";
import { useEffect, useState } from "react";
import { useRouter, useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  getMeeting, getDecisions, getActions, getGaps, streamAskMeeting, reprocessMeeting, toHistory,
  type Decision, type ActionItem, type Gap,
} from "@/lib/api";
import { auth } from "@/lib/auth";
import { Sidebar } from "@/components/sidebar";
import { StatusBadge } from "@/components/status-badge";
import { ConfidenceBar } from "@/components/confidence-bar";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";

const TABS = ["Decisions", "Actions", "Gaps", "Ask"] as const;
type Tab = typeof TABS[number];

const riskStyle = {
  low:    { text: "#34d399", border: "rgba(52,211,153,0.2)",  bg: "rgba(52,211,153,0.04)"  },
  medium: { text: "#fbbf24", border: "rgba(251,191,36,0.2)",  bg: "rgba(251,191,36,0.04)"  },
  high:   { text: "#f87171", border: "rgba(248,113,113,0.2)", bg: "rgba(248,113,113,0.04)" },
};

const ASK_EXAMPLES = [
  "What was the final decision on the timeline?",
  "Who is responsible for the next steps?",
  "What risks were left unresolved?",
  "Summarise this meeting in 3 bullet points.",
];

interface Turn { question: string; answer: string; error?: string; }

function AskTab({ meetingId }: { meetingId: string }) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);        // true from send until the stream ends
  const [waiting, setWaiting] = useState(false);  // true until the first token arrives

  const updateLast = (fn: (t: Turn) => Turn) =>
    setTurns(prev => prev.map((t, i) => (i === prev.length - 1 ? fn(t) : t)));

  const ask = async (q = question) => {
    if (!q.trim() || busy) return;
    const history = toHistory(turns);   // earlier exchanges, so follow-ups make sense
    setTurns(prev => [...prev, { question: q, answer: "" }]);
    setQuestion("");
    setBusy(true);
    setWaiting(true);
    try {
      for await (const event of streamAskMeeting(meetingId, q, history)) {
        if (event.type === "token") {
          setWaiting(false);
          updateLast(t => ({ ...t, answer: t.answer + (event.text ?? "") }));
        } else if (event.type === "error") {
          updateLast(t => ({ ...t, error: event.message ?? "Failed to get answer" }));
        }
      }
    } catch (e: unknown) {
      updateLast(t => ({ ...t, error: e instanceof Error ? e.message : "Failed to get answer" }));
    } finally {
      setBusy(false);
      setWaiting(false);
    }
  };

  return (
    <div className="animate-scale-in">
      {/* Example chips (only before the conversation starts) */}
      {turns.length === 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {ASK_EXAMPLES.map(q => (
            <button key={q}
              onClick={() => ask(q)}
              disabled={busy}
              className="px-3 py-1.5 rounded-lg text-xs transition-all"
              style={{ border: "1px solid rgba(255,255,255,0.06)", background: "rgba(22,27,39,0.6)", color: "#5a6070" }}
            >{q}</button>
          ))}
        </div>
      )}

      {/* Conversation */}
      {turns.length > 0 && (
        <div className="mb-4 space-y-4">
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
                    <p className="text-sm text-muted">Reading this meeting...</p>
                  </div>
                ) : (t.answer || !t.error) && (
                  <div className="rounded-xl p-4"
                    style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)" }}>
                    <p className="text-sm leading-relaxed text-ink whitespace-pre-wrap">
                      {t.answer}
                      {last && busy && <span className="inline-block w-1.5 h-4 ml-0.5 align-middle animate-pulse" style={{ background: "#4f7ef8" }} />}
                    </p>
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

      {/* Input */}
      <div className="rounded-xl p-4"
        style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)" }}>
        <Textarea
          placeholder={turns.length ? "Ask a follow-up..." : "Ask anything about this meeting..."}
          value={question}
          onChange={e => setQuestion(e.target.value)}
          rows={3}
          className="text-sm mb-3 bg-transparent border-none focus:ring-0 resize-none text-ink placeholder:text-muted w-full"
          onKeyDown={e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) ask(); }}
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
          <Button disabled={!question.trim() || busy} loading={waiting} onClick={() => ask()}>
            {waiting ? "Thinking..." : "Ask"}
          </Button>
        </div>
      </div>
    </div>
  );
}

export default function MeetingDetailPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [tab, setTab] = useState<Tab>("Decisions");
  const [retrying, setRetrying] = useState(false);

  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const { data: meeting, refetch: refetchMeeting } = useQuery({
    queryKey: ["meeting", id],
    queryFn: () => getMeeting(id),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "completed" || s === "failed" ? false : 3000;
    },
  });

  const handleRetry = async () => {
    setRetrying(true);
    try {
      await reprocessMeeting(id);
      await refetchMeeting();
    } finally {
      setRetrying(false);
    }
  };

  const isReady = meeting?.status === "completed";
  const { data: decisions } = useQuery({ queryKey: ["decisions", id], queryFn: () => getDecisions(id), enabled: isReady });
  const { data: actions }   = useQuery({ queryKey: ["actions",   id], queryFn: () => getActions(id),   enabled: isReady });
  const { data: gaps }      = useQuery({ queryKey: ["gaps",      id], queryFn: () => getGaps(id),      enabled: isReady });

  const counts: Partial<Record<Tab, number>> = {
    Decisions: decisions?.length,
    Actions:   actions?.length,
    Gaps:      gaps?.length,
  };

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 px-4 pt-20 pb-24 md:ml-44 md:px-0 md:pl-16 md:pr-10 md:pt-10 md:pb-12">

        {/* Header */}
        <div className="mb-8 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold text-ink tracking-tight">{meeting?.title ?? "Loading..."}</h1>
            {meeting && (
              <p className="mt-0.5 text-xs text-muted">
                {new Date(meeting.created_at).toLocaleDateString("en-US", {
                  month: "long", day: "numeric", year: "numeric",
                  hour: "2-digit", minute: "2-digit",
                })}
              </p>
            )}
          </div>
          {meeting && <StatusBadge status={meeting.status} />}
        </div>

        {/* Processing */}
        {(meeting?.status === "pending" || meeting?.status === "processing") && (
          <div className="rounded-xl py-10 px-6 flex flex-col items-center text-center"
            style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(79,126,248,0.1)" }}>
            <div className="flex gap-1.5 mb-4">
              {[0,1,2].map(i => (
                <span key={i} className="h-2 w-2 rounded-full bg-[#4f7ef8] animate-pulse" style={{ animationDelay: `${i*0.15}s` }} />
              ))}
            </div>
            <p className="text-sm font-semibold text-ink mb-1">Analysing your meeting...</p>
            <p className="text-xs text-muted max-w-xs">
              Usually 10-20 seconds. AI is extracting decisions, actions, and gaps.
            </p>
          </div>
        )}

        {meeting?.status === "failed" && (
          <div className="rounded-xl p-8 flex flex-col items-center text-center gap-4"
            style={{ background: "rgba(248,113,113,0.04)", border: "1px solid rgba(248,113,113,0.15)" }}>
            <div>
              <p className="text-sm font-medium text-red-400 mb-1">Processing failed</p>
              <p className="text-xs text-muted">The AI pipeline encountered an error. You can try again below.</p>
            </div>
            <Button
              onClick={handleRetry}
              loading={retrying}
              disabled={retrying}
              style={{
                background: "rgba(248,113,113,0.12)",
                border: "1px solid rgba(248,113,113,0.3)",
                color: "#f87171",
              }}
            >
              {retrying ? "Retrying..." : "Try Again"}
            </Button>
          </div>
        )}

        {/* Tabs */}
        {isReady && (
          <div className="animate-scale-in">
            <div className="mb-6 inline-flex gap-1 p-1 rounded-lg overflow-x-auto max-w-full"
              style={{ background: "rgba(15,17,23,0.8)", border: "1px solid rgba(255,255,255,0.05)" }}>
              {TABS.map(t => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className="px-4 py-1.5 text-sm font-medium rounded-md transition-all duration-150 flex-shrink-0"
                  style={tab === t
                    ? { background: "#4f7ef8", color: "#fff" }
                    : { color: "#5a6070" }
                  }
                >
                  {t}
                  {counts[t] != null && (
                    <span className="ml-1.5 text-xs opacity-60">{counts[t]}</span>
                  )}
                </button>
              ))}
            </div>

            {/* Decisions */}
            {tab === "Decisions" && (
              <div className="space-y-2">
                {decisions?.length === 0 && <p className="text-sm text-muted py-4">No decisions extracted.</p>}
                {decisions?.map((d: Decision, i) => (
                  <div key={d.id}
                    className="rounded-xl p-4 card-hover animate-slide-up"
                    style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)", animationDelay: `${i*0.04}s` }}>
                    <div className="flex items-start gap-3">
                      <span className="mt-0.5 text-xs flex-shrink-0" style={{ color: "#4f7ef8" }}>&#9670;</span>
                      <div className="flex-1">
                        <p className="text-sm text-ink leading-relaxed">{d.text}</p>
                        <div className="mt-2.5 flex items-center gap-4">
                          {d.owner && (
                            <span className="text-xs text-muted">Owner: <span className="text-subtle font-medium">{d.owner}</span></span>
                          )}
                          <div className="flex-1"><ConfidenceBar value={d.confidence} /></div>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Actions */}
            {tab === "Actions" && (
              <div className="space-y-2">
                {actions?.length === 0 && <p className="text-sm text-muted py-4">No action items extracted.</p>}
                {actions?.map((a: ActionItem, i) => (
                  <div key={a.id}
                    className="rounded-xl p-4 card-hover animate-slide-up"
                    style={{ background: "rgba(22,27,39,0.6)", border: "1px solid rgba(255,255,255,0.06)", animationDelay: `${i*0.04}s` }}>
                    <div className="flex items-start gap-3">
                      <span className="mt-0.5 flex-shrink-0 text-sm" style={{ color: "#6b96fa" }}>&#9675;</span>
                      <div className="flex-1">
                        <p className="text-sm text-ink leading-relaxed">{a.text}</p>
                        <div className="mt-2 flex flex-wrap gap-2 text-xs">
                          {a.assignee && (
                            <span className="rounded-md px-2 py-0.5"
                              style={{ background: "rgba(79,126,248,0.08)", border: "1px solid rgba(79,126,248,0.15)", color: "#6b96fa" }}>
                              {a.assignee}
                            </span>
                          )}
                          {a.depends_on && (
                            <span className="rounded-md px-2 py-0.5"
                              style={{ background: "rgba(248,113,113,0.06)", border: "1px solid rgba(248,113,113,0.15)", color: "#f87171" }}>
                              Blocked: {a.depends_on}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Gaps */}
            {tab === "Gaps" && (
              <div className="space-y-2">
                {gaps?.length === 0 && <p className="text-sm text-muted py-4">No gaps detected.</p>}
                {gaps?.map((g: Gap, i) => {
                  const s = riskStyle[g.risk_level];
                  return (
                    <div key={g.id}
                      className="rounded-xl p-4 flex items-start gap-4 animate-slide-up"
                      style={{ background: s.bg, border: `1px solid ${s.border}`, animationDelay: `${i*0.04}s` }}>
                      <span className="mt-0.5 text-xs font-bold uppercase tracking-widest flex-shrink-0" style={{ color: s.text }}>
                        {g.risk_level}
                      </span>
                      <p className="text-sm text-ink leading-relaxed">{g.description}</p>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Ask */}
            {tab === "Ask" && <AskTab meetingId={id} />}
          </div>
        )}
      </main>
    </div>
  );
}
