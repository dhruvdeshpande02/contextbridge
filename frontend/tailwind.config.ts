import type { Config } from "tailwindcss";

// White and cool grey, charcoal text, and one deep green. Red is only for problems.
// Everything is rounded, and depth is soft light rather than outlines.
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper:  "#ffffff",
        shade:  "#f3f5f5",
        rule:   "#dde2e1",
        field:  "#8b9794",                                                  // input borders
        ink:    "#18211f",
        muted:  "#55615e",
        panel:  { DEFAULT: "#0e5a45", deep: "#083a2e", soft: "#c5dcd4" },    // page header / quiet text on it
        mint:   { DEFAULT: "#d3eee0", deep: "#a3dabf" },                      // Ask AI page header
        accent: { DEFAULT: "#0e6b50", hover: "#0a5540", soft: "#dcece6" },
        danger: { DEFAULT: "#b3261e", soft: "#fbe9e8" },
      },
      fontFamily: { sans: ["Urbanist", "system-ui", "sans-serif"] },
      boxShadow: {
        soft: "0 1px 2px rgba(24,33,31,.05), 0 14px 34px -16px rgba(24,33,31,.22)",
        lift: "0 2px 4px rgba(24,33,31,.06), 0 22px 44px -16px rgba(24,33,31,.30)",
      },
      keyframes: {
        open: { "0%": { transform: "translateY(12px)" }, "100%": { transform: "none" } },
        read: { "0%, 30%, 100%": { backgroundColor: "#dde2e1" }, "10%": { backgroundColor: "#0e6b50" } },   // rule, accent, rule
        rise: { "0%": { transform: "translateY(40px)" }, "100%": { transform: "none" } },
      },
      animation: { read: "read 3.6s ease-in-out infinite", open: "open 0.16s ease-out both", rise: "rise 0.7s cubic-bezier(.2,.9,.25,1) both" },
    },
  },
  plugins: [],
};
export default config;
