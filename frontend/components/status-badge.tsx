import { cn } from "@/lib/utils";
import type { MeetingStatus } from "@/lib/api";

const cfg: Record<MeetingStatus, { label: string; style: string }> = {
  pending:    { label: "Waiting",    style: "text-muted" },
  processing: { label: "Processing", style: "rounded-full bg-accent-soft px-2.5 py-1 text-ink" },
  completed:  { label: "Ready",      style: "text-muted" },
  failed:     { label: "Failed",     style: "rounded-full bg-danger-soft px-2.5 py-1 text-danger" },
};

export function StatusBadge({ status }: { status: MeetingStatus }) {
  return <span className={cn("text-sm font-bold", cfg[status].style)}>{cfg[status].label}</span>;
}
