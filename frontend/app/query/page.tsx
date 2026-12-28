"use client";
import { useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { listMeetings, streamQueryMeetings } from "@/lib/api";
import { auth } from "@/lib/auth";
import { Conversation } from "@/components/conversation";
import { PageShell } from "@/components/page-shell";

const EXAMPLES = [
  "What keeps getting deferred?",
  "Who has the most action items?",
  "What risks were raised but never resolved?",
  "What was decided about the roadmap?",
];

export default function QueryPage() {
  const router = useRouter();
  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const { data: meetings } = useQuery({ queryKey: ["meetings"], queryFn: listMeetings });
  const titles = useMemo(() => Object.fromEntries((meetings ?? []).map(m => [m.id, m.title])), [meetings]);

  const ready = (meetings ?? []).filter(m => m.status === "completed");

  // Where the answers come from, beside the question box.
  const about = ready.length > 0 ? (
    <>
      <h2 className="font-bold">{ready.length === 1 ? "Reading from 1 meeting" : `Reading from ${ready.length} meetings`}</h2>
      <ul className="mt-3 space-y-2">
        {ready.slice(0, 3).map(m => (
          <li key={m.id}><Link href={`/meetings/${m.id}`} className="link">{m.title}</Link></li>
        ))}
      </ul>
      {ready.length > 3 && <Link href="/dashboard" className="mt-4 inline-block text-muted hover:text-ink">See all your meetings</Link>}
    </>
  ) : (
    <p className="text-muted">Nothing to read yet. <Link href="/meetings/upload" className="link text-ink">Upload a meeting</Link> and ask about it here.</p>
  );

  return (
    <PageShell mint title="Ask anything" sub="Answers come from all your meetings. Follow-up questions remember what you just asked.">
      <Conversation ask={streamQueryMeetings} examples={EXAMPLES} titles={titles} tourId="query-textarea"
        placeholder="What do you want to know?" waitingText="Reading your meetings…" aside={meetings ? about : <span />} />
    </PageShell>
  );
}
