/** The mark: a letter C with a suspension bridge across it.
    app/icon.svg and app/favicon.ico are the same drawing with thicker lines, for small sizes. */
export function BridgeLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="5.5 -1 42 42" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <path strokeWidth="4.6" d="M35 9A15.5 15.5 0 1 0 35 31" />
      <path strokeWidth="3.4" d="M10 24H45" />
      <path strokeWidth="2.4" d="M22 24V14Q26 22 45 23M22 14Q19 21 11 23" />
    </svg>
  );
}
