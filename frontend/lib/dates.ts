// "2027-01-15" is a calendar day, not an instant. Parsing it as midday local
// time keeps it on the same day in every timezone.
const asDay = (iso: string) => new Date(`${iso}T12:00:00`);

export const formatDay = (iso: string) =>
  asDay(iso).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

export const formatLongDay = (iso: string) =>
  asDay(iso).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

export const formatUploaded = (timestamp: string) =>
  new Date(timestamp).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** The pieces of a day, for setting the number large. */
export const dayParts = (iso: string) => {
  const d = asDay(iso);
  return { day: d.getDate(), month: d.toLocaleDateString("en-GB", { month: "short" }), weekday: d.toLocaleDateString("en-GB", { weekday: "short" }) };
};
