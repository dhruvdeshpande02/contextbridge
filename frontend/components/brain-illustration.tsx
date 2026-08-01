"use client";

/**
 * ContextBridge Logo — a circle connecting three concepts:
 * Notes (top) · Brain/AI (bottom-right) · People (bottom-left)
 */
export function BridgeLogo({ className = "" }: { className?: string }) {
  // Ring: center (20,20) radius 13. Nodes at 120° apart.
  // Top (notes): -90° → (20, 7)
  // Bottom-right (brain): 30° → (31.3, 26.5)
  // Bottom-left (people): 150° → (8.7, 26.5)
  return (
    <svg viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" className={className}>

      {/* Connecting arcs between nodes (ring with gaps at each node) */}
      {/* Arc: notes → brain */}
      <path d="M 24 7.6 A 13 13 0 0 1 32.7 22.7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity="0.5" />
      {/* Arc: brain → people */}
      <path d="M 28.7 29.7 A 13 13 0 0 1 11.3 29.7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity="0.5" />
      {/* Arc: people → notes */}
      <path d="M 7.3 22.7 A 13 13 0 0 1 16 7.6" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity="0.5" />

      {/* ── Node 1: Notes / Meeting Transcript (top) ── */}
      <circle cx="20" cy="7" r="5" stroke="currentColor" strokeWidth="1.4" />
      <line x1="17.5" y1="5.5" x2="22.5" y2="5.5" stroke="currentColor" strokeWidth="1"   strokeLinecap="round" />
      <line x1="17.5" y1="7"   x2="22.5" y2="7"   stroke="currentColor" strokeWidth="1"   strokeLinecap="round" />
      <line x1="17.5" y1="8.5" x2="21"   y2="8.5"  stroke="currentColor" strokeWidth="0.9" strokeLinecap="round" opacity="0.7" />

      {/* ── Node 2: Brain / AI (bottom-right) ── */}
      <circle cx="31.3" cy="26.5" r="5" stroke="currentColor" strokeWidth="1.4" />
      {/* left lobe */}
      <ellipse cx="30" cy="26.5" rx="1.4" ry="1.9" stroke="currentColor" strokeWidth="1.1" fill="none" />
      {/* right lobe */}
      <ellipse cx="32.6" cy="26.5" rx="1.4" ry="1.9" stroke="currentColor" strokeWidth="1.1" fill="none" />
      {/* center dividing line */}
      <line x1="31.3" y1="24.6" x2="31.3" y2="28.4" stroke="currentColor" strokeWidth="0.7" opacity="0.6" />

      {/* ── Node 3: People (bottom-left) ── */}
      <circle cx="8.7" cy="26.5" r="5" stroke="currentColor" strokeWidth="1.4" />
      {/* person: head + shoulders */}
      <circle cx="8.7" cy="24.5" r="1.4" stroke="currentColor" strokeWidth="1" />
      <path d="M 6 29 Q 6 27 8.7 27 Q 11.4 27 11.4 29"
        stroke="currentColor" strokeWidth="1" strokeLinecap="round" fill="none" />

    </svg>
  );
}

/** Alias used in the login/register branding panels. */
export function SmallBrainIcon({ className = "" }: { className?: string }) {
  return <BridgeLogo className={className} />;
}
