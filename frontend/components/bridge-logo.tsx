/** The mark: a bridge arch with a way through, like the arches in the page headers.
    app/icon.svg and app/favicon.ico are the same shape. */
export function BridgeLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" fill="currentColor" className={className} aria-hidden>
      <path d="M4 35V20a16 16 0 0 1 32 0v15h-6.5V20a9.5 9.5 0 0 0-19 0v15zM15 35V20a5 5 0 0 1 10 0v15z" />
    </svg>
  );
}
