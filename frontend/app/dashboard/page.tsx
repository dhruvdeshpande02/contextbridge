"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { listMeetings } from "@/lib/api";
import { auth } from "@/lib/auth";
import { formatUploaded } from "@/lib/dates";
import { DateBlock } from "@/components/date-block";
import { PageShell } from "@/components/page-shell";
import { StatusBadge } from "@/components/status-badge";
import { buttonClass } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";

export default function DashboardPage() {
  const router = useRouter();
  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const { data: meetings, isLoading, isError } = useQuery({
    queryKey: ["meetings"],
    queryFn: listMeetings,
    refetchInterval: 5000,
  });

  return (
    <PageShell title="Meetings"
      sub={meetings?.length
        ? <>{meetings.length} so far. <Link href="/query" className="link text-white">Ask a question across all of them</Link></>
        : "Turn a transcript into decisions, deadlines and loose ends."}
      action={<Link href="/meetings/upload" data-tour="upload-button" className={buttonClass()}>Upload a meeting</Link>}>

      {isLoading && <div className="space-y-6">{[1, 2, 3].map(i => <div key={i} className="skeleton h-28" />)}</div>}
      {isError && !meetings && <ErrorNote>Your meetings couldn&apos;t be loaded. Refresh the page, or log out and in again.</ErrorNote>}

      {meetings?.length === 0 && (
        <div className="max-w-xl">
          <h2 className="display text-4xl md:text-5xl">Nothing here yet</h2>
          <p className="mt-4 text-lg leading-relaxed text-muted">
            Upload your first transcript. You&apos;ll get its decisions, who owes what, and the questions nobody answered.
          </p>
        </div>
      )}

      {!!meetings?.length && (
        <ul className="grid gap-6 lg:grid-cols-2">
          {meetings.map(m => (
            <li key={m.id}>
              <Link href={`/meetings/${m.id}`} className="card card-link flex h-full gap-5 p-5">
                <DateBlock date={m.meeting_date} />
                <span className="flex min-w-0 flex-1 flex-col justify-between gap-4 py-1">
                  <span className="text-xl font-bold leading-snug tracking-[-0.01em]">{m.title}</span>
                  <span className="flex items-center justify-between gap-4 text-sm text-muted">
                    <span>Uploaded {formatUploaded(m.created_at)}</span>
                    <StatusBadge status={m.status} />
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </PageShell>
  );
}
