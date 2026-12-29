"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { uploadMeeting, uploadMeetingFile } from "@/lib/api";
import { auth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { PageShell } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { ErrorNote } from "@/components/ui/error-note";
import { Input, Textarea } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";

const FINDS = [
  { title: "Decisions", body: "“We decided to ship on Friday.”" },
  { title: "Action items", body: "“Alice will handle the API changes by the 15th.”" },
  { title: "Gaps", body: "Loose ends nobody flagged, like a deadline with no owner." },
];

const FORMATS = [
  { ext: ".vtt",  from: "Zoom, Google Meet and Teams captions" },
  { ext: ".txt",  from: "Otter, Rev or anything typed by hand" },
  { ext: ".docx", from: "Word minutes and Rev exports" },
];

const MODES = [{ value: "paste", label: "Paste text" }, { value: "file", label: "Choose a file" }] as const;

function FilePicker({ file, onFile }: { file: File | null; onFile: (f: File | null) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  if (file) {
    return (
      <div className="flex items-center justify-between gap-4 rounded-2xl border border-rule px-4 py-3">
        <p className="min-w-0 truncate"><span className="font-semibold">{file.name}</span> <span className="text-sm text-muted">{(file.size / 1024).toFixed(1)} KB</span></p>
        <Button type="button" variant="quiet" onClick={() => onFile(null)}>Remove</Button>
      </div>
    );
  }
  return (
    <>
      <button type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={e => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0]); }}
        className={cn("block w-full rounded-3xl border-2 border-dashed px-6 py-24 text-center transition-colors",
          dragging ? "border-panel bg-accent-soft" : "border-field hover:bg-shade")}>
        <span className="block text-2xl font-bold">Drop a transcript here, or browse</span>
        <span className="mt-3 block text-muted">.vtt, .txt or .docx</span>
      </button>
      <input ref={inputRef} type="file" accept=".vtt,.txt,.docx" className="hidden" aria-label="Transcript file"
        onChange={e => { const f = e.target.files?.[0]; if (f) onFile(f); }} />
    </>
  );
}

export default function UploadPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  useEffect(() => { if (!auth.isLoggedIn()) router.replace("/login"); }, [router]);

  const [mode, setMode] = useState<"paste" | "file">("paste");
  const [title, setTitle] = useState("");
  const [meetingDate, setMeetingDate] = useState("");
  const [transcript, setTranscript] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const wordCount = transcript.split(/\s+/).filter(Boolean).length;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (mode === "paste" && !transcript.trim()) { setError("Paste the transcript first."); return; }
    if (mode === "file" && !file) { setError("Choose a transcript file first."); return; }

    setLoading(true);
    try {
      const meeting = mode === "paste"
        ? await uploadMeeting(title, transcript, meetingDate || undefined)
        : await uploadMeetingFile(title, file!, meetingDate || undefined);
      queryClient.invalidateQueries({ queryKey: ["meetings"] });
      router.push(`/meetings/${meeting.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "The upload didn't go through. Try again.");
      setLoading(false);
    }
  };

  return (
    <PageShell title="Upload a meeting" sub="Paste a transcript or choose a file. It's usually ready in 10 to 20 seconds; a long one can take a minute or two.">
      <div className="gap-14 lg:grid lg:grid-cols-[minmax(0,1fr)_20rem]">
        <form onSubmit={handleSubmit} className="space-y-9">
          <div>
            <div className="flex flex-col gap-6 sm:flex-row sm:gap-4">
              <div className="flex-1">
                <label htmlFor="title" className="mb-2 block font-bold">Title</label>
                <Input id="title" placeholder="Sprint planning, week 24" value={title} onChange={e => setTitle(e.target.value)} required />
              </div>
              <div className="sm:w-60">
                <label htmlFor="meeting-date" className="mb-2 block font-bold">Meeting date (optional)</label>
                <Input id="meeting-date" type="date" value={meetingDate} onChange={e => setMeetingDate(e.target.value)} aria-describedby="date-help" />
              </div>
            </div>
            <p id="date-help" className="mt-2 text-sm text-muted">The date turns “by next Wednesday” into a real deadline. If you leave it empty, we look for one in the transcript.</p>
          </div>

          <div data-tour="upload-mode-toggle">
            <div className="mb-3 flex items-center justify-between gap-4">
              <Segmented label="How to add the transcript" value={mode} options={MODES} onChange={m => { setMode(m); setError(""); }} />
              {mode === "paste" && wordCount > 0 && <span className="text-sm tabular-nums text-muted">{wordCount.toLocaleString("en-GB")} words</span>}
            </div>
            {mode === "paste" ? (
              <Textarea aria-label="Transcript" rows={15} value={transcript} onChange={e => setTranscript(e.target.value)}
                placeholder={"Alice: We decided to ship the onboarding flow on Friday.\nBob: I'll handle the backend changes.\nAlice: We still haven't settled the rate limits."} />
            ) : <FilePicker file={file} onFile={setFile} />}
            <p className="mt-2 text-sm text-muted">Keep the speakers&apos; names in. That&apos;s how tasks get matched to people. The limit is 400,000 characters, about 7 hours of talk.</p>
          </div>

          {error && <ErrorNote>{error}</ErrorNote>}

          <div className="flex justify-end gap-4">
            <Button type="button" variant="quiet" onClick={() => router.back()}>Cancel</Button>
            <Button type="submit" loading={loading}>{loading ? "Uploading…" : "Upload meeting"}</Button>
          </div>
        </form>

        <div className="mt-14 self-start rounded-3xl bg-shade p-7 lg:mt-0" data-tour="upload-tips">
          <section>
            <h2 className="display mb-5 text-2xl">What you get</h2>
            <dl className="space-y-4 text-[0.95rem]">
              {FINDS.map(f => (
                <div key={f.title}><dt className="font-semibold">{f.title}</dt><dd className="text-muted">{f.body}</dd></div>
              ))}
            </dl>
          </section>
          <section className="mt-10">
            <h2 className="display mb-5 text-2xl">Files that work</h2>
            <dl className="space-y-3 text-[0.95rem]">
              {FORMATS.map(f => (
                <div key={f.ext} className="grid grid-cols-[3.5rem_1fr]"><dt className="font-semibold">{f.ext}</dt><dd className="text-muted">{f.from}</dd></div>
              ))}
            </dl>
          </section>
        </div>
      </div>
    </PageShell>
  );
}
