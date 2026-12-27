"use client";
import { useEffect, useMemo } from "react";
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

  return (
    <PageShell title="Ask anything" sub="Answers come from all your meetings. Follow-up questions remember what you just asked.">
      <div className="max-w-3xl">
      <Conversation ask={streamQueryMeetings} examples={EXAMPLES} titles={titles} tourId="query-textarea"
        placeholder="What do you want to know?" waitingText="Reading your meetings…" />
      </div>
    </PageShell>
  );
}
