"use client";
import { useEffect, useState } from "react";
import { useRouter, useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  getMeeting, getDecisions, getActions, getGaps, streamAskMeeting, reprocessMeeting, type Gap,
} from "@/lib/api";
import { auth } from "@/lib/auth";
import { formatLongDay, formatUploaded } from "@/lib/dates";
import { cn } from "@/lib/utils";
import { Conversation } from "@/components/conversation";
import { DateBlock } from "@/components/date-block";
import { PageShell } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";
import { Segmented } from "@/components/ui/segmented";

const EXAMPLES = [
  "What was the final decision on the timeline?",
  "Who is responsible for the next steps?",
  "Summarise this meeting in 3 bullet points.",
];

const VIEWS = [{ value: "minutes", label: "Minutes" }, { value: "ask", label: "Ask" }] as const;

const RISK: Record<Gap["risk_level"], { label: string; style: string; rank: number }> = {
  high:   { label: "High risk",   style: "bg-danger text-white", rank: 0 },
  medium: { label: "Medium risk", style: "bg-danger-soft text-danger", rank: 1 },
  low:    { label: "Low risk",    style: "bg-paper text-muted", rank: 2 },
};

function Section({ title, count, empty, children }: { title: string; count?: number; empty: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="display mb-5 text-3xl md:text-4xl">{title}</h2>
      {count === undefined ? <div className="skeleton h-28" /> : count === 0 ? <p className="text-lg text-muted">{empty}</p> : children}
    </section>
  );
}

export default function MeetingDetailPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [view, setView] = useState<"minutes" | "ask">("minutes");   // small screens only; wide ones show both
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState("");

  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const { data: meeting, isError, refetch: refetchMeeting } = useQuery({
    queryKey: ["meeting", id],
    queryFn: () => getMeeting(id),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "completed" || s === "failed" ? false : 3000;
    },
  });

  const handleRetry = async () => {
    setRetrying(true);
    setRetryError("");
    try {
      await reprocessMeeting(id);
      await refetchMeeting();
    } catch (e: unknown) {
      setRetryError(e instanceof Error ? e.message : "Couldn't start again. Try once more.");
    } finally {
      setRetrying(false);
    }
  };

  const isReady = meeting?.status === "completed";
  const { data: decisions } = useQuery({ queryKey: ["decisions", id], queryFn: () => getDecisions(id), enabled: isReady });
  const { data: actions }   = useQuery({ queryKey: ["actions",   id], queryFn: () => getActions(id),   enabled: isReady });
  const { data: gaps }      = useQuery({ queryKey: ["gaps",      id], queryFn: () => getGaps(id),      enabled: isReady });

  // Soonest deadline first, undated last; riskiest gap first.
  const byDue  = [...(actions ?? [])].sort((a, b) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999"));
  const byRisk = [...(gaps ?? [])].sort((a, b) => RISK[a.risk_level].rank - RISK[b.risk_level].rank);

  const sub = meeting && (meeting.meeting_date ? formatLongDay(meeting.meeting_date) : `Uploaded ${formatUploaded(meeting.created_at)}`);

  return (
    <PageShell named title={meeting?.title ?? (isError ? "Meeting not found" : "Loading…")} sub={sub}>
      {isError && !meeting && <ErrorNote>This meeting couldn&apos;t be loaded. It may not exist, or you may need to log in again.</ErrorNote>}

      {(meeting?.status === "pending" || meeting?.status === "processing") && (
        <div role="status">
          <p className="display text-3xl md:text-5xl">Reading the transcript…</p>
          <p className="mt-4 max-w-lg text-lg leading-relaxed text-muted">This usually takes 10 to 20 seconds, or a minute or two for a long meeting. The page fills in by itself, so there&apos;s no need to refresh.</p>
        </div>
      )}

      {meeting?.status === "failed" && (
        <div>
          <h2 className="display text-3xl text-danger md:text-5xl">This one didn&apos;t go through</h2>
          <p className="mt-4 max-w-lg text-lg leading-relaxed text-muted">The transcript couldn&apos;t be processed. It&apos;s saved, so you can try again without uploading it.</p>
          <Button className="mt-8" onClick={handleRetry} loading={retrying}>{retrying ? "Starting…" : "Try again"}</Button>
          {retryError && <div className="mt-8 max-w-md"><ErrorNote>{retryError}</ErrorNote></div>}
        </div>
      )}

      {isReady && (
        <>
          <Segmented label="View" value={view} options={VIEWS} onChange={setView} className="mb-10 flex xl:hidden" />
          <div className="gap-14 xl:grid xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className={cn("space-y-16", view !== "minutes" && "hidden xl:block")}>
              <Section title="Decisions" count={decisions?.length} empty="No decisions were found in this meeting.">
                <ul className="divide-y divide-rule rounded-3xl bg-shade px-6 md:px-8">
                  {decisions?.map(d => (
                    <li key={d.id} className="py-6">
                      <p className="max-w-[46ch] text-xl font-semibold leading-snug">{d.text}</p>
                      <p className="mt-2">
                        <span className={d.owner ? "font-bold text-accent" : "text-muted"}>{d.owner ?? "No owner"}</span>
                        {d.confidence < 0.7 && <span className="ml-4 text-muted">Not stated clearly, so check with the team</span>}
                      </p>
                    </li>
                  ))}
                </ul>
              </Section>

              <Section title="Action items" count={actions?.length} empty="No tasks were found in this meeting.">
                <ul className="space-y-4">
                  {byDue.map(a => (
                    <li key={a.id} className="card flex items-center gap-5 p-4">
                      <DateBlock date={a.due_date} due />
                      <div className="flex min-w-0 flex-1 flex-col justify-center gap-1 pr-2">
                        <p className={a.assignee ? "font-bold" : "text-muted"}>{a.assignee ?? "Unassigned"}</p>
                        <p className="max-w-[60ch] text-lg leading-snug">{a.text}</p>
                        {a.depends_on && <p className="text-sm text-muted">Waiting on: {a.depends_on}</p>}
                      </div>
                    </li>
                  ))}
                </ul>
              </Section>

              <Section title="Gaps" count={gaps?.length} empty="No loose ends were found.">
                <ul className="divide-y divide-rule rounded-3xl bg-shade px-6 md:px-8">
                  {byRisk.map(g => (
                    <li key={g.id} className="grid gap-x-6 gap-y-2 py-5 sm:grid-cols-[8rem_1fr]">
                      <span><span className={cn("inline-block whitespace-nowrap rounded-full px-3 py-1 text-sm font-bold", RISK[g.risk_level].style)}>{RISK[g.risk_level].label}</span></span>
                      <p className="max-w-[60ch] text-lg leading-snug">{g.description}</p>
                    </li>
                  ))}
                </ul>
              </Section>
            </div>

            <aside className={cn(view !== "ask" && "hidden xl:block")}>
              <div className="xl:sticky xl:top-24">
                <h2 className="display mb-5 text-3xl">Ask about it</h2>
                <Conversation ask={(q, history) => streamAskMeeting(id, q, history)} examples={EXAMPLES} compact
                  placeholder="What do you want to know?" waitingText="Reading this meeting…" />
              </div>
            </aside>
          </div>
        </>
      )}
    </PageShell>
  );
}
