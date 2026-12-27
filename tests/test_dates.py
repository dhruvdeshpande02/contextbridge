"""Deadline resolution — every case is checked against a real calendar."""
from datetime import date

import pytest

from app.services.dates import normalize_extraction, resolve_deadline

FRI_JUL_10 = date(2026, 7, 10)   # Friday
WED_AUG_12 = date(2026, 8, 12)   # Wednesday


@pytest.mark.parametrize("phrase, anchor, expected", [
    # the two cases the eval caught gpt-4o-mini getting wrong
    ("by next Wednesday", FRI_JUL_10, date(2026, 7, 15)),
    ("next Friday", WED_AUG_12, date(2026, 8, 21)),
    # next-week forms
    ("Wednesday next week", FRI_JUL_10, date(2026, 7, 15)),
    ("by Wednesday next week", WED_AUG_12, date(2026, 8, 19)),
    ("next week Monday", WED_AUG_12, date(2026, 8, 17)),
    # upcoming occurrence
    ("by Friday", WED_AUG_12, date(2026, 8, 14)),
    ("this Thursday", WED_AUG_12, date(2026, 8, 13)),
    ("coming Monday", FRI_JUL_10, date(2026, 7, 13)),
    ("by Monday", FRI_JUL_10, date(2026, 7, 13)),
    ("Friday", FRI_JUL_10, date(2026, 7, 17)),          # bare same weekday = a week later
    ("this Friday", FRI_JUL_10, date(2026, 7, 10)),     # "this" same weekday = that day
    # day words
    ("end of day today", WED_AUG_12, WED_AUG_12),
    ("EOD", WED_AUG_12, WED_AUG_12),
    ("by tomorrow afternoon", WED_AUG_12, date(2026, 8, 13)),
    # week / month ends
    ("end of the week", WED_AUG_12, date(2026, 8, 14)),
    ("end of next week", WED_AUG_12, date(2026, 8, 21)),
    ("by the end of the month", FRI_JUL_10, date(2026, 7, 31)),
    ("end of next month", date(2026, 1, 15), date(2026, 2, 28)),
    ("end of this month", date(2028, 2, 3), date(2028, 2, 29)),   # leap year
    # not relative / not handled -> None (keep the model's date)
    ("by July 8th", FRI_JUL_10, None),
    # a weekday next to an explicit date is not relative: the date wins
    ("by Friday, July 10th", date(2026, 7, 2), None),
    ("by Friday, July 31st", date(2026, 7, 21), None),
    ("Friday 10 July", date(2026, 7, 2), None),
    ("Friday, Sept. 4", WED_AUG_12, None),
    ("Friday the 10th", date(2026, 7, 2), None),
    ("Friday 7/10", date(2026, 7, 2), None),
    ("Friday 2026-07-10", date(2026, 7, 2), None),
    # ...but times and ordinary words that look like months are not dates
    ("by Friday 5pm", WED_AUG_12, date(2026, 8, 14)),
    ("Friday at 10:30", WED_AUG_12, date(2026, 8, 14)),
    ("Friday, maybe 3 of us", WED_AUG_12, date(2026, 8, 14)),
    ("Friday, may slip", WED_AUG_12, date(2026, 8, 14)),
    ("end of sprint", FRI_JUL_10, None),
    ("next quarter", FRI_JUL_10, None),
    ("", FRI_JUL_10, None),
    (None, FRI_JUL_10, None),
])
def test_resolve_deadline(phrase, anchor, expected):
    assert resolve_deadline(phrase, anchor) == expected


def test_normalize_uses_extracted_meeting_date_as_anchor():
    result = {"meeting_date": "2026-07-10", "action_items": [
        {"text": "Send invite", "due_phrase": "by next Wednesday", "due_date": "2026-07-12"},   # model's wrong date
        {"text": "Draft doc", "due_phrase": "by July 31st", "due_date": "2026-07-31"},         # explicit: kept
        {"text": "Audit certs", "due_phrase": "by Friday, July 24th", "due_date": "2026-07-24"},  # weekday + date: kept
        {"text": "Bad iso", "due_phrase": None, "due_date": "sometime"},                       # invalid: dropped
    ]}
    out = normalize_extraction(result, reference_date=date(2026, 12, 14))
    assert [a["due_date"] for a in out["action_items"]] == ["2026-07-15", "2026-07-31", "2026-07-24", None]


def test_normalize_falls_back_to_reference_date():
    result = {"meeting_date": None, "action_items": [{"text": "x", "due_phrase": "tomorrow", "due_date": None}]}
    assert normalize_extraction(result, reference_date=date(2026, 12, 14))["action_items"][0]["due_date"] == "2026-12-15"
