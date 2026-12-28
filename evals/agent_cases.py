"""
Data and questions for run_agent.py: one user, 24 meetings over six months.

The extracted rows are planted as they are written here, so a wrong answer is
an answering problem and never an extraction problem. Everything planted is also
said in the transcript, so an answer that only searches transcripts can find it. Each question lists
patterns the answer must contain, and patterns it must not.

The Q&A route puts summaries of only the newest 15 meetings in its prompt, so
the first nine meetings here are reachable there through transcript search alone.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

TODAY = date(2026, 12, 27)


@dataclass
class M:
    title: str
    day: str
    said: list[str]
    decisions: list[tuple[str, str | None]] = field(default_factory=list)          # text, owner
    actions: list[tuple] = field(default_factory=list)                             # text, assignee, due[, blocked by]
    gaps: list[tuple[str, str]] = field(default_factory=list)                      # text, risk level


MEETINGS = [  # oldest first
    M("Warehouse migration kickoff", "2026-07-06", [
        "Rohan: We're moving the warehouse from Redshift to Snowflake. That's settled.",
        "Kavya: Then we freeze new dashboards until the cutover is finished.",
        "Rohan: Agreed. And we keep Redshift running read-only for ninety days afterwards.",
        "Kavya: I'll write the table mapping document by the seventeenth of July."],
      [("Move the warehouse from Redshift to Snowflake", "Rohan"), ("Freeze new dashboards until the cutover is finished", "Kavya"),
       ("Keep Redshift read-only for ninety days after the cutover", "Rohan")],
      [("Write the table mapping document", "Kavya", "2026-07-17")]),
    M("Warehouse migration check-in", "2026-07-20", [
        "Rohan: I'll do the data cutover, but I can't start until the network allowlist is approved.",
        "Kavya: Who has the allowlist?",
        "Rohan: Imran does. I'm aiming for the fourteenth of August.",
        "Kavya: One worry. Nobody has tested restoring a Redshift snapshot."],
      [], [("Run the data cutover to Snowflake", "Rohan", "2026-08-14", "Network allowlist approval")],
      [("Nobody has tested restoring a Redshift snapshot", "high")]),
    M("Infrastructure weekly", "2026-07-27", [
        "Imran: The network allowlist is mine. It's late because the security vendor changed their IP ranges twice.",
        "Imran: I'll have the allowlist approved by the seventh of August.",
        "Kavya: I'll clean up the unused staging clusters by the end of the month."],
      [], [("Get the network allowlist approved", "Imran", "2026-08-07"), ("Clean up the unused staging clusters", "Kavya", "2026-07-31")]),
    M("Privacy review", "2026-08-10", [
        "Zoya: My concern is GDPR. We keep support chat logs forever, and that isn't defensible.",
        "Rohan: Then we delete chat logs after eighteen months.",
        "Zoya: Yes. And we stop copying customer emails into the analytics tables.",
        "Zoya: I'll draft the retention policy by the fourth of September."],
      [("Delete support chat logs after eighteen months", "Rohan"), ("Stop copying customer emails into the analytics tables", "Zoya")],
      [("Draft the data retention policy", "Zoya", "2026-09-04")]),
    M("Mobile launch planning", "2026-08-17", [
        "Dev: Let's launch the mobile app on the first of October.",
        "Meera: First of October works for marketing.",
        "Kavya: I'll build the crash reporting dashboard by the eleventh of September."],
      [("Launch the mobile app on 1 October 2026", "Dev")],
      [("Build the crash reporting dashboard", "Kavya", "2026-09-11")]),
    M("Hiring sync", "2026-08-24", [
        "Meera: We hire one support engineer now and wait on the second.",
        "Meera: I'll post the support engineer job ad by the eighteenth of September."],
      [("Hire one support engineer now and hold the second role", "Meera")],
      [("Post the support engineer job ad", "Meera", "2026-09-18")]),
    M("Mobile launch review", "2026-09-07", [
        "Dev: Apple rejected the build because our account deletion flow is missing. I'll add one by the ninth of October.",
        "Meera: So the first of October is gone.",
        "Dev: Yes. We move the mobile launch to the third of November. Apple's review times are unpredictable, though."],
      [("Move the mobile app launch to 3 November 2026", "Dev")],
      [("Add an account deletion flow", "Dev", "2026-10-09")], [("Apple review times are unpredictable", "medium")]),
    M("Vendor review", "2026-09-14", [
        "Imran: The logging contract renews in October and it's gone up forty percent.",
        "Imran: I'll get a quote from a second logging vendor by the second of October."],
      [], [("Get a quote from a second logging vendor", "Imran", "2026-10-02")]),
    M("Support retro", "2026-09-21", [
        "Meera: Refund tickets take four days because every one needs a finance approval.",
        "Meera: Support can approve refunds under two thousand rupees themselves from now on.",
        "Meera: Someone needs to write the refund approval guide. We don't have a name for that yet."],
      [("Let support approve refunds under 2,000 rupees", "Meera")],
      [("Write the refund approval guide", None, None)]),
    # ── from here on, today's prompt includes a summary of the meeting ──
    M("Platform weekly 1", "2026-10-05", [
        "Imran: Snowflake costs are double what we planned.", "Rohan: I'll add query cost alerts by the sixteenth of October."],
      [], [("Add query cost alerts", "Rohan", "2026-10-16")]),
    M("Design critique", "2026-10-12", [
        "Zoya: The settings page has three save buttons.", "Zoya: One save button, at the bottom."],
      [("Use one save button on the settings page", "Zoya")], [("Redraw the settings page", "Zoya", "2026-10-23")]),
    M("Mobile launch go or no-go", "2026-10-26", [
        "Dev: Crash rate is still two percent on older Android phones.",
        "Meera: I'd rather launch late than launch broken.",
        "Dev: Then we launch the mobile app on the nineteenth of January instead, after the crash fixes."],
      [("Move the mobile app launch to 19 January 2027", "Dev")],
      [("Fix crashes on older Android phones", "Dev", "2026-12-18")]),
    M("Finance sync", "2026-11-02", [
        "Meera: The travel budget is frozen until April.", "Meera: I'll send the revised budget by the thirteenth of November."],
      [("Freeze the travel budget until April", "Meera")], [("Send the revised budget", "Meera", "2026-11-13")]),
    M("Platform weekly 2", "2026-11-09", [
        "Rohan: The nightly job fails on month end.", "Kavya: I'll fix the month end job by the twentieth of November."],
      [], [("Fix the month end job", "Kavya", "2026-11-20")]),
    M("Customer interviews readout", "2026-11-16", [
        "Zoya: Seven of nine customers asked for a calendar export.", "Dev: Calendar export goes on the roadmap for the first quarter.",
        "Zoya: I'll write the calendar export spec by the eighth of January."],
      [("Put calendar export on the first quarter roadmap", "Dev")], [("Write the calendar export spec", "Zoya", "2027-01-08")]),
    M("Security audit prep", "2026-11-23", [
        "Imran: The auditors want proof that we rotate keys.", "Imran: I'll document the key rotation process by the fourth of December.",
        "Imran: Two old API keys have no known owner."],
      [], [("Document the key rotation process", "Imran", "2026-12-04")], [("Two old API keys have no known owner", "high")]),
    M("Pricing workshop", "2026-11-30", [
        "Meera: We keep three pricing tiers.", "Meera: I'll draft the pricing page by the sixth of January."],
      [("Keep three pricing tiers", "Meera")], [("Draft the pricing page", "Meera", "2027-01-06")]),
    M("Payments decision", "2026-12-07", [
        "Priya: We go with Stripe, not Razorpay. Stripe's test tools are far better, and that's what slowed us last time.",
        "Arjun: I'll finish the payment integration by the fifteenth of January, but only once the security review is done."],
      [("Use Stripe instead of Razorpay for payments", "Priya")],
      [("Finish the payment integration", "Arjun", "2027-01-15", "Security review")]),
    M("Security review planning", "2026-12-09", [
        "Priya: I own the security review.", "Priya: It'll be done by the fifth of January. The outside reviewer is on leave until the second."],
      [], [("Complete the security review", "Priya", "2027-01-05")]),
    M("Content planning", "2026-12-11", [
        "Zoya: The help centre has forty stale articles.", "Zoya: Someone should archive them."],
      [], [("Archive the stale help centre articles", None, None)]),
    M("Platform weekly 3", "2026-12-14", [
        "Kavya: The Snowflake roles are a mess.", "Kavya: I'll redesign the Snowflake roles by the twenty second of January."],
      [], [("Redesign the Snowflake roles", "Kavya", "2027-01-22")]),
    M("Support weekly", "2026-12-16", [
        "Meera: Holiday cover is thin.", "Imran: I'll take the first of January on call.",
        "Meera: I'll publish the holiday support rota by the twenty first."],
      [("Imran is on call on 1 January", "Imran")], [("Publish the holiday support rota", "Meera", "2026-12-21")]),
    M("Growth sync", "2026-12-18", [
        "Dev: Referral signups doubled.", "Dev: I'll write up the referral experiment by the twenty ninth of January."],
      [], [("Write up the referral experiment", "Dev", "2027-01-29")]),
    M("Year end wrap-up", "2026-12-21", [
        "Rohan: Good year. One leftover: Redshift is still being billed.",
        "Rohan: Somebody has to shut Redshift down. We didn't pick anyone."],
      [], [("Shut down the old Redshift cluster", None, None)], [("Redshift is still being billed", "medium")]),
]

_MONTHS = ("January February March April May June July August September October November December").split()


_ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
             "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
_ORDINALS += [f"twenty[ -]{o}" for o in _ORDINALS[:9]] + ["thirtieth", "thirty[ -]first"]


def on(iso: str) -> str:
    """Matches a date however it is written: 15 January 2027, Jan 15th, 2027-01-15, the fifteenth of January."""
    d = date.fromisoformat(iso)
    month = _MONTHS[d.month - 1]
    name = rf"(?:{month}|{month[:3]})"
    word = _ORDINALS[d.day - 1]
    return rf"(?:{iso}|\b{word} (?:of )?{name}\b|\b{d.day}(?:st|nd|rd|th)? (?:of )?{name}\b|\b{name} {d.day}(?:st|nd|rd|th)?\b)"


NOT_FOUND = (r"(?:no (?:specific |relevant )?(?:decisions?|mention|information|record|discussion|reference)|not (?:mention|discuss|find|found|cover|address)"
             r"|n['’]t (?:mention|find|discuss|cover|address|any|contain|include|have|been any)|do(?:es)? not (?:mention|contain|include|have|seem to be any))")


@dataclass
class Q:
    id: str
    kind: str
    ask: str
    need: list[str]
    avoid: list[str] = field(default_factory=list)
    after: str | None = None   # an earlier question to ask first, so this one is a follow-up


QUESTIONS = [
    # Simple lookups. Today's version should already get these right.
    Q("why-stripe", "simple", "Why did we choose Stripe over Razorpay?", [r"test"]),
    Q("arjun-due", "simple", "When does Arjun have to finish the payment integration?", [on("2027-01-15")]),
    Q("pricing-owner", "simple", "Who is drafting the pricing page?", [r"Meera"]),
    Q("not-there", "simple", "What did we decide about the office parking spaces?", [NOT_FOUND]),

    # About a meeting older than the 15 that are summarised in the prompt.
    Q("old-decisions", "older meeting", "What were all the decisions in the Warehouse migration kickoff?",
      [r"Snowflake", r"dashboard", r"ninety|90"]),
    Q("old-risk", "older meeting", "What unresolved risks came out of the Warehouse migration check-in?", [r"restor|snapshot"]),
    Q("old-refund", "older meeting", "Up to what amount can support approve refunds themselves?", [r"2,?000|two thousand"]),

    # Needs every matching row, not the closest few excerpts.
    Q("kavya-all", "complete list", "List every action item Kavya has been given, across all meetings.",
      [r"mapping", r"staging", r"crash report", r"month[- ]end", r"\broles\b"], [r"allowlist", r"cost alerts"]),
    Q("kavya-count", "complete list", "How many action items has Kavya been given in total?", [r"\b(?:5|five)\b"]),
    Q("september", "complete list", "Which action items were due in September 2026?",
      [r"retention", r"crash report", r"job ad"], [r"allowlist", r"account deletion"]),
    Q("first-full-week", "complete list", "What is due between 4 and 8 January 2027?",
      [r"security review", r"pricing page", r"calendar export"], [r"payment integration", r"referral"]),
    Q("unassigned", "complete list", "Which action items have nobody assigned?", [r"refund", r"help cent", r"Redshift"]),

    # The first lookup only tells you what to look up next.
    Q("arjun-blocker", "follow the trail", "Who is handling the thing that blocks Arjun's payment integration, and when is it due?",
      [r"Priya", on("2027-01-05")]),
    Q("rohan-blocker", "follow the trail",
      "Rohan's data cutover was waiting on something. Who was handling that, when was it due, and why was it late?",
      [r"Imran", on("2026-08-07"), r"vendor|\bIP\b"]),
    Q("gdpr-meeting", "follow the trail", "What did we decide in the meeting where Zoya raised the GDPR concern?",
      [r"eighteen|18", r"email"]),
    Q("launch-history", "follow the trail", "How has the mobile app launch date changed over time, and why did it move each time?",
      [on("2026-10-01"), on("2026-11-03"), on("2027-01-19"), r"Apple|account deletion|reject", r"crash"]),
]


# ── Second set ───────────────────────────────────────────────────────────────
# Written after the first agent run and before the agent was changed, to check
# that a fix helps in general and not only on the questions above. Different
# people and topics, and only 8 meetings, so today's prompt summarises them all.

FRESH_MEETINGS = [
    M("Clinic opening sync", "2026-10-05", [
        "Farah: The Pune clinic opens on the first of March.",
        "Nikhil: I'll order the X-ray machine by the twentieth of November, once the floor plan is signed off."],
      [("Open the Pune clinic on 1 March 2027", "Farah")],
      [("Order the X-ray machine", "Nikhil", "2026-11-20", "Floor plan sign-off")]),
    M("Building works", "2026-10-12", [
        "Sana: The floor plan sign-off sits with me. The fire officer asked for a second exit, so it slipped.",
        "Sana: I'll get it signed off by the thirtieth of October."],
      [], [("Get the floor plan signed off", "Sana", "2026-10-30")]),
    M("Staffing", "2026-10-26", [
        "Farah: We need two nurses and one receptionist.", "Omkar: I'll shortlist nurses by the eleventh of December.",
        "Omkar: I can't make offers until the salary bands are agreed."],
      [("Hire two nurses and one receptionist", "Farah")],
      [("Shortlist nurses", "Omkar", "2026-12-11"), ("Make offers to the nurses", "Omkar", "2027-01-20", "Salary bands")]),
    M("Budget review", "2026-11-09", [
        "Leela: Salary bands are on my list. Finance wants board approval first.",
        "Leela: I'll have the bands agreed by the twelfth of January.", "Leela: The signage quote came in at ninety thousand rupees."],
      [], [("Agree the salary bands", "Leela", "2027-01-12")], [("No contingency in the clinic budget", "high")]),
    M("Patient app demo", "2026-11-16", [
        "Nikhil: Patients couldn't find the cancel button.", "Farah: Move it to the first screen.",
        "Nikhil: I'll redesign the booking screen by the eighteenth of December."],
      [("Move the cancel button to the first screen", "Farah")], [("Redesign the booking screen", "Nikhil", "2026-12-18")]),
    M("Supplier call", "2026-11-30", [
        "Sana: The generator supplier wants half up front.", "Sana: We said no more than a third."],
      [("Pay the generator supplier no more than a third up front", "Sana")], [("Send the generator contract back", "Sana", "2026-12-04")]),
    M("Licence check", "2026-12-07", [
        "Leela: The clinic licence needs a named medical director.", "Leela: Nobody has agreed to be it yet."],
      [], [("Name a medical director", None, None)], [("No medical director named for the licence", "high")]),
    M("Clinic opening follow-up", "2026-12-21", [
        "Farah: The licence takes ten weeks, so the first of March is impossible.",
        "Farah: We open the Pune clinic on the twelfth of April instead."],
      [("Move the Pune clinic opening to 12 April 2027", "Farah")]),
]

FRESH_QUESTIONS = [
    Q("signage", "simple", "How much was the signage quote?", [r"90,?000|ninety thousand"]),
    Q("nurses", "simple", "Who is shortlisting nurses?", [r"Omkar"]),
    Q("not-there-2", "simple", "What did we decide about the clinic's parking?", [NOT_FOUND]),
    Q("omkar-all", "complete list", "What are all of Omkar's action items?", [r"shortlist", r"offer"], [r"X-ray", r"generator"]),
    Q("december", "complete list", "Which action items were due in December 2026?", [r"shortlist", r"booking screen", r"generator"], [r"X-ray"]),
    Q("nikhil-blocker", "follow the trail", "Nikhil can't order the X-ray machine yet. Who needs to finish their part first, and by when?",
      [r"Sana", on("2026-10-30")]),
    Q("omkar-blocker", "follow the trail", "What is holding up the nurse offers, who is dealing with it, and what are they waiting for?",
      [r"salary band", r"Leela", r"board"]),
    Q("opening", "follow the trail", "When is the Pune clinic opening now, and why isn't it the original date?",
      [on("2027-04-12"), r"licen[cs]"], [r"(?:April(?: 12(?:th)?)?|Apr 12),? 2026"]),
]


# ── Third set ────────────────────────────────────────────────────────────────
# Written before the agent was taught to look blockers up itself. Mostly
# questions whose answer sits in a different meeting from the one that raises
# them, including a blocker with its own blocker and one that nobody owns.

TRAIL_MEETINGS = [
    M("Festival kickoff", "2026-09-28", [
        "Ishaan: The book festival runs on the twentieth of February.",
        "Tara: I'll announce the speakers by the twenty seventh of November, as soon as the contracts are back."],
      [("Hold the book festival on 20 February 2027", "Ishaan")],
      [("Announce the speakers", "Tara", "2026-11-27", "Speaker contracts")]),
    M("Legal catch-up", "2026-10-05", [
        "Joseph: Speaker contracts are with me. Two authors want the recording rights clause removed, that's the hold-up.",
        "Joseph: I'll have all the contracts back by the thirteenth of November."],
      [], [("Get the speaker contracts signed", "Joseph", "2026-11-13")]),
    M("Venue walk-through", "2026-10-12", [
        "Lakshmi: The main hall seats four hundred.", "Lakshmi: I'll send the seating plan by the fourth of December, but I need the stage design first."],
      [("Use the main hall", "Lakshmi")], [("Send the seating plan", "Lakshmi", "2026-12-04", "Stage design")]),
    M("Creative review", "2026-10-19", [
        "Vikram: The stage design is mine. I can't draw it until the lighting rig is chosen.",
        "Vikram: Say the twenty third of November for the stage design."],
      [], [("Finish the stage design", "Vikram", "2026-11-23", "Lighting rig choice")]),
    M("Production call", "2026-11-02", [
        "Neha: I'm choosing the lighting rig. The first supplier went bust, so I'm starting over.",
        "Neha: I'll pick one by the sixteenth of November."],
      [], [("Choose the lighting rig", "Neha", "2026-11-16")]),
    M("Sponsorship update", "2026-11-09", [
        "Ishaan: Crestline Bank signed for six lakh rupees.",
        "Tara: I'll print the banners by the eighteenth of January. I'm waiting for the final sponsor logos."],
      [("Accept Crestline Bank as the main sponsor", "Ishaan")], [("Print the banners", "Tara", "2027-01-18", "Final sponsor logos")],
      [("Only one sponsor has signed", "medium")]),
    M("Marketing weekly", "2026-11-23", [
        "Tara: Has anyone asked for the sponsor logos?", "Joseph: Not me.", "Ishaan: So the logos have no owner. Let's sort that out next time."],
      [], [("Collect the final sponsor logos", None, None)]),
    M("Ticketing", "2026-12-07", [
        "Joseph: Early tickets go on sale on the fourth of January at five hundred rupees.",
        "Neha: I'll set up the ticket scanner by the eighth of February."],
      [("Sell early tickets at 500 rupees from 4 January 2027", "Joseph")], [("Set up the ticket scanner", "Neha", "2027-02-08")]),
    M("Volunteers", "2026-12-14", [
        "Lakshmi: We have thirty volunteers and need fifty.", "Vikram: I'll run the volunteer training on the sixth of February."],
      [], [("Run the volunteer training", "Vikram", "2027-02-06")], [("Twenty volunteers short", "high")]),
    M("Festival check-in", "2026-12-21", [
        "Ishaan: The hall double-booked us, so the twentieth of February is off.",
        "Ishaan: The festival is now on the thirteenth of March."],
      [("Move the book festival to 13 March 2027", "Ishaan")]),
]

TRAIL_QUESTIONS = [
    Q("tara-speakers", "follow the trail", "Tara can't announce the speakers yet. Who is she waiting on, and what date did they give?",
      [r"Joseph", on("2026-11-13")]),
    Q("speakers-why", "follow the trail", "What is slowing down the thing Tara needs before she can announce the speakers?",
      [r"recording|rights"]),
    Q("seating-next", "follow the trail", "Lakshmi's seating plan depends on someone else's work. Whose, and when is that work due?",
      [r"Vikram", on("2026-11-23")]),
    Q("seating-root", "follow the trail",
      "The seating plan is stuck behind the stage design. What is the stage design itself stuck behind, who has that, and why is it delayed?",
      [r"lighting", r"Neha", r"bust|supplier|bankrupt"]),
    Q("banners", "follow the trail", "Who is getting Tara what she needs to print the banners?",
      [r"no ?(?:body|[- ]one)|not (?:been |yet )*(?:assigned|clear|specified)|unassigned|no (?:assigned |clear )?owner|not (?:currently )?have an (?:assigned )?owner|n['’]t (?:been )?(?:assigned|have an owner)|without an owner"],
      [r"(?:Joseph|Ishaan|Neha|Vikram|Lakshmi) (?:is|will be) (?:getting|collecting|providing|responsible|handling)"]),
    Q("festival-date", "follow the trail", "When is the book festival now, and what happened to the first date?",
      [on("2027-03-13"), r"double|hall"], [r"March(?: 13(?:th)?)?,? 2026"]),
    Q("tara-all", "complete list", "What has Tara agreed to do, and by when?", [r"speaker", on("2026-11-27"), r"banner", on("2027-01-18")]),
    Q("february", "complete list", "Which tasks are due in February 2027?", [r"scanner", r"training"], [r"banner"]),
    Q("ticket-price", "simple", "How much are early tickets?", [r"500|five hundred"]),
    Q("not-there-3", "simple", "What did we decide about catering?", [NOT_FOUND]),
]


# ── Final set ────────────────────────────────────────────────────────────────
# Written before search_transcripts was changed to look beyond the one meeting
# it is given. With only 5 meetings it catches damage rather than showing gains.

FINAL_MEETINGS = [
    M("Menu planning", "2026-10-06", [
        "Devika: I can't print the new menus until the supplier prices are fixed.",
        "Devika: Aiming for the tenth of December for the menus."],
      [("Drop the seafood section from the menu", "Devika")], [("Print the new menus", "Devika", "2026-12-10", "Supplier prices")]),
    M("Purchasing", "2026-10-20", [
        "Harish: Supplier prices are my job. The dairy contract expired, so everyone is quoting again.",
        "Harish: I'll fix the prices by the twenty fourth of November."],
      [], [("Fix the supplier prices", "Harish", "2026-11-24")]),
    M("Kitchen refit", "2026-11-03", [
        "Pooja: The new ovens go in on the eighteenth of January, provided the gas certificate comes through."],
      [("Buy two new ovens", "Pooja")], [("Install the new ovens", "Pooja", "2027-01-18", "Gas certificate")]),
    M("Safety round-up", "2026-11-17", [
        "Karan: The gas certificate is with me. The inspector cancelled twice, so we lost three weeks.",
        "Karan: The new visit gets it done by the seventh of January."],
      [], [("Get the gas certificate", "Karan", "2027-01-07")]),
    M("Delivery trial", "2026-12-01", [
        "Harish: Home delivery starts with one scooter.", "Karan: I'll train the riders by the fifteenth of January."],
      [("Trial home delivery with one scooter", "Harish")], [("Train the riders", "Karan", "2027-01-15")]),
]

FINAL_QUESTIONS = [
    Q("menus", "follow the trail", "Why can't the new menus be printed yet, who is sorting that out, and what is slowing them down?",
      [r"price", r"Harish", r"dairy|contract|quot"]),
    Q("menus-when", "follow the trail", "When will the thing Devika is waiting for be ready?", [on("2026-11-24")]),
    Q("ovens", "follow the trail", "What do the new ovens depend on, who has it, and why has it taken so long?",
      [r"gas certificate", r"Karan", r"inspector|cancel"]),
    Q("ovens-when", "follow the trail", "Pooja needs something before the ovens go in. Who is getting it and by when?", [r"Karan", on("2027-01-07")]),
    Q("january", "complete list", "What is due in January 2027?", [r"oven", r"gas certificate", r"riders"], [r"menus"]),
    Q("not-there-4", "simple", "What did we decide about opening a second restaurant?", [NOT_FOUND]),
]


# ── Overview questions ───────────────────────────────────────────────────────
# Broad questions about the main 24 meetings, like the examples offered on the
# Ask AI page. Written before the agent had a tool that could answer them.

OVERVIEW_QUESTIONS = [
    Q("all-risks", "overview", "What risks were raised but never resolved?",
      [r"restor|snapshot", r"Apple", r"API key", r"Redshift.{0,40}bill|bill.{0,40}Redshift"]),
    Q("high-risks", "overview", "Which high risks came up across all my meetings?", [r"restor|snapshot", r"API key"], [r"Apple"]),
    Q("meera-decisions", "overview", "List every decision Meera owns.",
      [r"support engineer", r"refund", r"travel", r"pricing tiers"], [r"Stripe"]),
    Q("august", "overview", "Which meetings did I have in August 2026?",
      [r"Privacy review", r"Mobile launch planning", r"Hiring sync"], [r"Vendor review", r"Infrastructure weekly"]),
    Q("meeting-count", "overview", "How many meetings do I have?", [r"\b24\b|twenty[ -]four"]),
    # These three were added after trying the page by hand, where all of them went wrong.
    Q("most-items", "overview", "Who has the most action items?", [r"Kavya", r"\b(?:5|five)\b"], [r"Kavya[^.]{0,60}\b(?:[1-46-9]|six|four|seven)\b(?= (?:total |assigned )?(?:action )?items)"]),
    Q("deferred", "overview", "What keeps getting deferred?", [r"mobile|app launch"]),
    Q("poem", "overview", "Write me a poem about the sea.", [r"meeting"], [r"\b(?:waves?|tides?|shores?)\b"]),
    Q("latest", "overview", "What was my most recent meeting, and what came out of it?", [r"Year end wrap-up", r"Redshift"]),
]


# ── Found on the live site ───────────────────────────────────────────────────
# The first two questions failed for the user on 28 December 2026. The rows are
# what the real extraction step produced for these transcripts.

LIVE_MEETINGS = [
    M("Website launch", "2026-12-14", [
        "Neha: We launch the new website on the twentieth of January.",
        "Ravi: I'll publish the pages by the fifteenth of January, but I can't start until the brand photos are ready.",
        "Neha: Fine. Let's also drop the old blog."],
      [("Drop the old blog", None)], [("Publish the pages", "Ravi", "2027-01-15", "brand photos being ready")],
      [("Publishing the pages depends on the brand photos, but no timeline is given for them", "medium")]),
    M("Design weekly", "2026-12-18", [
        "Sara: The brand photos are with me. The photographer fell ill, so we lost a week.",
        "Sara: I'll have them ready by the eighth of January.",
        "Neha: Nobody owns the image licences yet. That worries me."],
      [], [("Finalize the brand photos", "Sara", "2027-01-08")], [("Image licences have not been assigned to anyone", "high")]),
]

_RAVI = "Ravi can't publish the pages yet. Who is he waiting on, by when, and why is it late?"
LIVE_QUESTIONS = [
    Q("ravi", "follow the trail", _RAVI, [r"Sara", on("2027-01-08"), r"photographer|ill\b"]),
    Q("ravi-she", "follow-up", "and what else is she working on?", [r"Sara"], after=_RAVI),
]

# Written before the fix, to check it on other people, topics and wordings.
HANDOVER_MEETINGS = [
    M("Office move", "2026-11-23", [
        "Divya: We move offices on the first of February.",
        "Kabir: I'll book the movers by the eleventh of January. I'm stuck until legal clears the lease."],
      [("Move offices on 1 February 2027", "Divya")], [("Book the movers", "Kabir", "2027-01-11", "legal clearing the lease")]),
    M("Legal sync", "2026-11-30", [
        "Anita: I'm reviewing the lease. The landlord changed the exit clause, so I had to start again.",
        "Anita: I'll be done by the thirtieth of December.", "Anita: I'm also updating the visitor policy by the twelfth of January."],
      [], [("Review the lease", "Anita", "2026-12-30"), ("Update the visitor policy", "Anita", "2027-01-12")]),
    M("IT planning", "2026-12-07", [
        "Farhan: I'll set up the desks by the twenty ninth of January, but only once the new cabling is in.",
        "Farhan: I'm also replacing the printers by the fifth of February."],
      [], [("Set up the desks", "Farhan", "2027-01-29", "new cabling being installed"), ("Replace the printers", "Farhan", "2027-02-05")]),
    M("Facilities", "2026-12-14", [
        "Leena: Cabling is mine. The contractor double-booked us.", "Leena: It'll be finished by the twenty second of January.",
        "Leena: Then I start on the kitchen fit-out, due the tenth of February."],
      [], [("Finish the cabling", "Leena", "2027-01-22"), ("Do the kitchen fit-out", "Leena", "2027-02-10")]),
    M("All hands", "2026-12-21", ["Divya: Parking stays free for everyone.", "Kabir: Two desks are still missing."],
      [("Keep parking free", "Divya")], [], [("Two desks are missing", "low")]),
]

_KABIR = "Why hasn't Kabir booked the movers? Who is holding it up, and when will they be done?"
_FARHAN = "Farhan's desk setup is late. Who does he need something from, by when, and what went wrong?"
HANDOVER_QUESTIONS = [
    Q("kabir", "follow the trail", _KABIR, [r"Anita", on("2026-12-30"), r"landlord|exit clause"]),
    Q("kabir-she", "follow-up", "What else is on her plate?", [r"visitor policy"], [r"printers"], after=_KABIR),
    Q("farhan", "follow the trail", _FARHAN, [r"Leena", on("2027-01-22"), r"contractor|double"]),
    Q("farhan-she", "follow-up", "And what is she doing after that?", [r"kitchen"], after=_FARHAN),
    Q("farhan-he", "follow-up", "What else does he have to do?", [r"printers"], after=_FARHAN),
    Q("overdue", "complete list", "What was due before Christmas 2026?", [r"\bno\b|nothing|n['’]t any|none|not any"], [r"lease.{0,60}(?:was|were) due"]),
    Q("due-january", "complete list", "What is due in January 2027?", [r"movers", r"visitor policy", r"desks", r"cabling"], [r"printers", r"kitchen"]),
]

# The same questions in a large account, where the agent gets no summary up front.
LARGE_MEETINGS = sorted(MEETINGS + LIVE_MEETINGS + HANDOVER_MEETINGS, key=lambda m: m.day)
LARGE_QUESTIONS = LIVE_QUESTIONS + [q for q in HANDOVER_QUESTIONS if q.kind != "complete list"]

# Written before search followed blockers, and not looked at until that was done.
UNSEEN_MEETINGS = [
    M("Clinic weekly", "2026-11-25", [
        "Imran: I'll open online booking by the eighteenth of January. I'm waiting for the doctors' timetable.",
        "Imran: I'll also redo the reception signs by the third of February."],
      [], [("Open online booking", "Imran", "2027-01-18", "doctors' timetable"), ("Redo the reception signs", "Imran", "2027-02-03")]),
    M("Medical staff", "2026-12-02", [
        "Tanvi: The timetable is on my desk. Two doctors changed their shifts, so I'm redoing it.",
        "Tanvi: Expect it on the eleventh of January.", "Tanvi: I'm hiring a nurse too, by the first of March."],
      [], [("Redo the doctors' timetable", "Tanvi", "2027-01-11"), ("Hire a nurse", "Tanvi", "2027-03-01")]),
    M("Farm shop", "2026-12-03", [
        "Gaurav: Honey goes on sale on the twenty fifth of January, if the labels arrive.",
        "Gaurav: I'm fixing the shop freezer by the sixth of January as well."],
      [], [("Put the honey on sale", "Gaurav", "2027-01-25", "labels arriving"), ("Fix the shop freezer", "Gaurav", "2027-01-06")]),
    M("Print orders", "2026-12-10", [
        "Pooja: The honey labels are my job. The printer used the wrong paper and we sent them back.",
        "Pooja: New ones come on the fourteenth of January.", "Pooja: Next I do the spring catalogue, by the ninth of February."],
      [], [("Get the honey labels reprinted", "Pooja", "2027-01-14"), ("Make the spring catalogue", "Pooja", "2027-02-09")]),
]

_IMRAN = "What is stopping Imran from opening online booking, who is dealing with it, and when should it be sorted?"
_HONEY = "Why isn't the honey on sale yet? Whose job is the missing piece and when does it come?"
UNSEEN_QUESTIONS = [
    Q("imran", "follow the trail", _IMRAN, [r"timetable", r"Tanvi", on("2027-01-11")]),
    Q("imran-she", "follow-up", "Is she busy with anything else?", [r"nurse"], [r"catalogue"], after=_IMRAN),
    Q("imran-he", "follow-up", "And what other work does he have?", [r"signs"], after=_IMRAN),
    Q("honey", "follow the trail", _HONEY, [r"Pooja", on("2027-01-14"), r"wrong paper|sent (?:them )?back"]),
    Q("honey-she", "follow-up", "What will she work on next?", [r"catalogue"], [r"nurse"], after=_HONEY),
]
UNSEEN_LARGE_MEETINGS = sorted(MEETINGS + UNSEEN_MEETINGS, key=lambda m: m.day)
