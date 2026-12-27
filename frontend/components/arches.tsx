import { useId } from "react";
import { cn } from "@/lib/utils";

// Arches inside arches, like looking through a bridge toward the light.
// Outermost first; each is lit a little more than the one before.
const LAYERS: [light: string, dark: string][] = [
  ["#14664f", "#0d5140"],
  ["#1c775d", "#11604a"],
  ["#2b8a6e", "#187157"],
  ["#4ba186", "#2a876b"],
  ["#82c0aa", "#51a48a"],
  ["#c0e0d4", "#8fc7b3"],
  ["#ffffff", "#e0f0ea"],
];

export function Arches({ className, animate }: { className?: string; animate?: boolean }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="0 0 600 420" preserveAspectRatio="xMidYMax slice" className={cn("block", className)} aria-hidden>
      <defs>
        {LAYERS.map(([light, dark], i) => (
          <linearGradient key={i} id={`${id}${i}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={light} /><stop offset="1" stopColor={dark} />
          </linearGradient>
        ))}
      </defs>
      {LAYERS.map((_, i) => {
        const r = 290 - i * 39;                 // half width, and the radius of the top
        const cx = 300 + i * 7;                 // drifts right, so you see the inner walls
        const top = 24 + i * 46;
        return (
          <path key={i} d={`M${cx - r} 440 V${top + r} A${r} ${r} 0 0 1 ${cx + r} ${top + r} V440 Z`} fill={`url(#${id}${i})`}
            className={animate ? "animate-rise" : undefined} style={animate ? { animationDelay: `${i * 0.05}s` } : undefined} />
        );
      })}
    </svg>
  );
}
