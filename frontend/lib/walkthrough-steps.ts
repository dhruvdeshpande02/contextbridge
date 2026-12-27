export type WalkthroughPlacement = "top" | "bottom" | "left" | "right" | "center";

export interface WalkthroughStep {
  path: string;
  selector: string | null;
  title: string;
  body: string;
  placement: WalkthroughPlacement;
}

export const WALKTHROUGH_STEPS: WalkthroughStep[] = [
  {
    path: "/dashboard",
    selector: null,
    title: "A quick look around",
    body: "You'll see how to upload a transcript, what you get back, the calendar, and how to ask questions. It takes about a minute.",
    placement: "center",
  },
  {
    path: "/dashboard",
    selector: '[data-tour="nav-meetings"]',
    title: "Your meetings",
    body: "Every meeting you upload is listed here. New ones say Processing until they're ready.",
    placement: "bottom",
  },
  {
    path: "/dashboard",
    selector: '[data-tour="upload-button"]',
    title: "Upload a transcript",
    body: "Paste the text or choose a file. It's usually ready in 10 to 20 seconds, and you can leave the page while it works.",
    placement: "left",
  },
  {
    path: "/dashboard",
    selector: '[data-tour="nav-calendar"]',
    title: "Calendar",
    body: "Meetings and deadlines from your transcripts, placed on the days they fall.",
    placement: "bottom",
  },
  {
    path: "/dashboard",
    selector: '[data-tour="nav-ask-ai"]',
    title: "Ask across every meeting",
    body: "Ask something like “what keeps getting deferred?” and the answer draws on all your meetings, not just one.",
    placement: "bottom",
  },
  {
    path: "/meetings/upload",
    selector: '[data-tour="upload-mode-toggle"]',
    title: "Paste or choose a file",
    body: "Captions from Zoom, Meet or Teams work, and so do text and Word files. Keep the speakers' names in, so tasks go to the right people.",
    placement: "bottom",
  },
  {
    path: "/meetings/upload",
    selector: '[data-tour="upload-tips"]',
    title: "What you get back",
    body: "Decisions with their owner, action items with who and by when, and gaps: loose ends nobody flagged.",
    placement: "left",
  },
  {
    path: "/meetings/upload",
    selector: null,
    title: "Inside a meeting",
    body: "Decisions, action items and gaps are listed together, with the deadlines highlighted. You can ask questions about that meeting there too.",
    placement: "center",
  },
  {
    path: "/calendar",
    selector: '[data-tour="calendar-legend"]',
    title: "What the colours mean",
    body: "Green is a deadline, dark grey is a meeting. Select any day to see everything on it.",
    placement: "bottom",
  },
  {
    path: "/query",
    selector: '[data-tour="query-textarea"]',
    title: "Ask a question",
    body: "Each answer names the meetings it came from. You can ask follow-ups like “and who owns that?”",
    placement: "bottom",
  },
  {
    path: "/query",
    selector: null,
    title: "That's everything",
    body: "Upload a transcript to try it. You can replay this tour any time from Help.",
    placement: "center",
  },
];
