"""
Deterministic resolution of relative deadlines ("next Wednesday", "end of the
month") against the date a meeting took place.

The extraction model is good at spotting *what* the deadline phrase is but
unreliable at weekday arithmetic (the eval caught it resolving "next
Wednesday", said on Friday July 10, to Sunday July 12). So extraction returns
the phrase verbatim and this module does the calendar maths.

Conventions (documented because "next Friday" is genuinely ambiguous in
English):
  * "<weekday>" / "this <weekday>" / "coming <weekday>"
        -> the next occurrence after the meeting day (same weekday = a week later
           for a bare weekday, the same day for "this")
  * "next <weekday>" / "<weekday> next week"
        -> that weekday in the FOLLOWING calendar week (weeks start Monday);
           said on Fri Jul 10, "next Wednesday" is Wed Jul 15
  * "today" / "end of day" / "EOD" / "tonight" -> the meeting day
  * "tomorrow" -> the day after
  * "end of (the/this) week" -> Friday of the meeting's week
  * "end of next week" -> Friday of the following week
  * "end of (the/this) month" -> last day of the month; "end of next month" likewise
  * a phrase that names an actual date is never relative, even with a weekday
    in it: "Friday, July 10th" means July 10, not "the next Friday"
Anything else (explicit dates such as "July 8th", "end of sprint", "next
quarter") returns None, and the model's own ISO date is kept.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

_WEEKDAYS = {name: i for i, name in enumerate(
    ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
_WEEKDAY_RE = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_MONTH_RE = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
             r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
# "July 10", "10 July", "10th of July", "the 10th", "7/10", "2026-07-10"
_EXPLICIT_DATE = re.compile(
    rf"\b{_MONTH_RE} \d{{1,2}}\b"
    rf"|\b\d{{1,2}}(?:st|nd|rd|th)?(?: of)? {_MONTH_RE}(?!\w)"
    r"|\b\d{1,2}(?:st|nd|rd|th)\b|\b\d{1,2}/\d{1,2}\b|\b\d{4}-\d{2}-\d{2}\b")


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _end_of_month(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def resolve_deadline(phrase: str | None, anchor: date) -> date | None:
    """Calendar date for a relative deadline phrase said on `anchor`, or None
    if the phrase isn't one of the relative forms handled here."""
    if not phrase:
        return None
    p = re.sub(r"\s+", " ", phrase.lower().replace("’", "'")).strip()

    if _EXPLICIT_DATE.search(p):
        return None
    if re.search(r"\bend of next month\b", p):
        first_next = _end_of_month(anchor) + timedelta(days=1)
        return _end_of_month(first_next)
    if re.search(r"\bend of (the |this )?month\b", p):
        return _end_of_month(anchor)
    if re.search(r"\bend of next week\b", p):
        return _monday(anchor) + timedelta(days=7 + 4)
    if re.search(r"\bend of (the |this )?week\b", p):
        friday = _monday(anchor) + timedelta(days=4)
        return max(friday, anchor)

    m = re.search(rf"\b(next|this|coming)?\s*{_WEEKDAY_RE}\b(\s+next week)?", p)
    if m:
        modifier, weekday = m.group(1), _WEEKDAYS[m.group(2)]
        if modifier == "next" or re.search(r"\bnext week\b", p):   # "next Wed", "Wed next week", "next week Wed"
            return _monday(anchor) + timedelta(days=7 + weekday)
        days = (weekday - anchor.weekday()) % 7
        if days == 0 and modifier != "this":
            days = 7
        return anchor + timedelta(days=days)

    if re.search(r"\btomorrow\b", p):
        return anchor + timedelta(days=1)
    if re.search(r"\b(today|tonight|eod|end of (the )?day|close of business|cob)\b", p):
        return anchor
    return None


def _iso(value) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def normalize_extraction(result: dict, reference_date: date) -> dict:
    """
    Post-process an extraction result in place: resolve each action item's
    relative `due_phrase` against the meeting date (the extracted one if valid,
    else `reference_date`) and overwrite the model's `due_date` when the phrase
    is one of the handled relative forms. Also drops impossible ISO strings.
    """
    anchor = _iso(result.get("meeting_date")) or reference_date
    for item in result.get("action_items", []):
        resolved = resolve_deadline(item.get("due_phrase"), anchor)
        if resolved is not None:
            item["due_date"] = resolved.isoformat()
        elif item.get("due_date") and _iso(item["due_date"]) is None:
            item["due_date"] = None
    return result
