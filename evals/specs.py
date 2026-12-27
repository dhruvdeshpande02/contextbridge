"""
Scenario specs for the synthetic dataset. Each spec tells the generator
what kind of meeting to write and which facts to plant, so the gold labels
are known by construction. Vary length, format, team size and the hard
cases (relative dates, unowned work, disagreements, distractors).
"""

COMMON_QUESTIONS = (
    "Write exactly 7 questions: 2 of type 'lookup' (a specific fact), 1 'owner' (who owns/decided something), "
    "1 'date' (a date or deadline), 1 'multi_hop' (needs two facts stated in different parts of the meeting), "
    "1 'summary' (e.g. the main outcomes), and 1 'unanswerable' (plausible for this meeting but NOT answered "
    "anywhere in it)."
)

SPECS = [
    {
        "id": "s01", "format": "text", "length_words": 900, "reference_date": "2026-06-23",
        "title": "Sprint 14 planning",
        "scenario": "A 4-person product team plans a two-week sprint for a mobile app checkout redesign.",
        "plant": [
            "2 clear decisions with named owners",
            "1 tentative decision ('let's probably go with...') that should get lower confidence",
            "3 action items: one due 'next Friday' (relative), one with an explicit date, one with no deadline",
            "1 action item that is blocked on another team's API",
            "1 implied gap: a deadline is set but nobody takes ownership of QA",
        ],
    },
    {
        "id": "s02", "format": "vtt", "length_words": 1500, "reference_date": "2026-07-02",
        "title": "Incident review: payment outage",
        "scenario": "An engineering post-mortem for a 40-minute payment outage caused by an expired TLS certificate.",
        "plant": [
            "2 decisions about preventing recurrence, with owners",
            "4 action items with assignees, two with explicit dates",
            "1 implied gap: on-call rotation gap mentioned in passing and never resolved",
            "1 implied gap: a monitoring alert everyone assumes someone else owns",
            "small talk and digressions that are irrelevant to the outcomes",
        ],
    },
    {
        "id": "s03", "format": "text", "length_words": 600, "reference_date": "2026-07-10",
        "title": "1:1 manager and engineer",
        "scenario": "A short weekly 1:1 between an engineering manager and a senior engineer about career growth and a migration project.",
        "plant": [
            "1 decision (the engineer will lead the database migration)",
            "2 action items, one due 'end of the month'",
            "no explicit disagreements; at most 1 low-risk gap",
        ],
    },
    {
        "id": "s04", "format": "text", "length_words": 2200, "reference_date": "2026-07-15",
        "title": "Quarterly roadmap prioritisation",
        "scenario": "Six stakeholders (product, sales, engineering, design, support, finance) argue over Q3 roadmap priorities.",
        "plant": [
            "3 decisions, one reversed later in the same meeting (gold should contain only the final decision)",
            "a disagreement between sales and engineering about a feature that is left unresolved (implied gap, high risk)",
            "4 action items, one assigned to 'the design team' rather than a person",
            "budget numbers and percentages that make good lookup questions",
        ],
    },
    {
        "id": "s05", "format": "vtt", "length_words": 800, "reference_date": "2026-07-21",
        "title": "Vendor selection call",
        "scenario": "Three people compare two analytics vendors and pick one.",
        "plant": [
            "1 decision to choose a vendor, owner named, with the reason stated",
            "2 action items: legal review by an explicit date, a pilot 'starting the week after next'",
            "1 implied gap: data-residency requirement raised but never checked",
        ],
    },
    {
        "id": "s06", "format": "text", "length_words": 2500, "reference_date": "2026-08-04",
        "title": "All-hands engineering sync",
        "scenario": "A long engineering sync with 7 people covering infra costs, hiring, a security audit and a launch date.",
        "plant": [
            "4 decisions spread across the meeting, each with an owner",
            "6 action items across different people, mixing explicit and relative deadlines",
            "facts that relate across sections (e.g. hiring freeze mentioned early affects a launch plan discussed late) for multi_hop questions",
            "2 implied gaps of different risk levels",
        ],
    },
    {
        "id": "s07", "format": "text", "length_words": 700, "reference_date": "2026-08-12",
        "title": "Design critique",
        "scenario": "Two designers and a PM review onboarding screens; mostly opinions, few firm outcomes.",
        "plant": [
            "only 1 firm decision; several opinions that are NOT decisions (gold must not include them)",
            "1 action item with no assignee",
            "1 implied gap: accessibility review never scheduled",
        ],
    },
    {
        "id": "s08", "format": "vtt", "length_words": 2000, "reference_date": "2026-08-19",
        "title": "Customer escalation review",
        "scenario": "Support, account management and engineering discuss an enterprise customer threatening to churn over data-export bugs.",
        "plant": [
            "2 decisions (a hotfix and a goodwill credit), owners named",
            "3 action items, one due 'this Thursday', one depending on the hotfix landing",
            "1 high-risk implied gap: the promised fix date to the customer is earlier than engineering's estimate",
        ],
    },
    {
        "id": "s09", "format": "text", "length_words": 1200, "reference_date": "2026-09-01",
        "title": "Hiring committee debrief",
        "scenario": "Four interviewers debrief on two candidates for a backend role.",
        "plant": [
            "1 decision to extend an offer to one candidate, owner named",
            "2 action items (reference checks by an explicit date, compensation approval)",
            "1 implied gap: a concern about one candidate raised and not followed up",
        ],
    },
    {
        "id": "s10", "format": "text", "length_words": 3000, "reference_date": "2026-09-09",
        "title": "Platform migration working session",
        "scenario": "A long technical working session of 5 engineers planning a migration from a monolith to services.",
        "plant": [
            "5 decisions about architecture, each with an owner",
            "7 action items with assignees, mixed deadlines, two with dependencies on each other",
            "dense technical detail with similar-sounding components (good distractors for retrieval)",
            "2 implied gaps: data migration rollback plan missing; an unowned shared library",
        ],
    },
]
