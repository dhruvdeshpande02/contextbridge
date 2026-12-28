"""
Builds the context the Q&A model sees, besides the question itself:

  * label_chunk       - every transcript excerpt is prefixed with the meeting
                        it came from and that meeting's date, so the model
                        never merges two people/projects from different meetings
  * meeting_digest    - the decisions, action items and gaps already extracted
                        for a meeting (owners, assignees, due dates, risk levels)
  * meetings_overview - every meeting with its status and date, plus the digests
                        of recent meetings. The Ask AI page used this before the
                        agent; evals/run_agent.py still compares against it.

Used by the Q&A routes and by the eval harness, so both see the same prompt.
"""
from __future__ import annotations

from app.models.meeting import Meeting, MeetingStatus

# Cap on how many meetings get a full digest in cross-meeting questions, so the
# prompt stays bounded as a user's meeting count grows.
MAX_DIGEST_MEETINGS = 15


def meeting_date_label(meeting: Meeting) -> str:
    # The upload date is deliberately NOT used here: models read any date next
    # to "meeting date" as the day the meeting happened.
    return meeting.meeting_date.isoformat() if meeting.meeting_date else "unknown"


def label_chunk(text: str, meeting: Meeting) -> str:
    return f'[Meeting: "{meeting.title}" | meeting date: {meeting_date_label(meeting)}]\n{text}'


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def meeting_digest(meeting: Meeting) -> str:
    decisions, actions, gaps = meeting.decisions, meeting.action_items, meeting.gaps
    lines = [
        f'Meeting "{meeting.title}" (meeting date: {meeting_date_label(meeting)}; '
        f"uploaded {meeting.created_at.date().isoformat()}, which is not the meeting date)",
        f"Counts: {_plural(len(decisions), 'decision')}, {_plural(len(actions), 'action item')}, "
        f"{_plural(len(gaps), 'unresolved risk')}",
    ]
    if not meeting.meeting_date:
        lines.append("Note: this meeting's date is unknown, so relative deadlines said in it "
                     "('next Wednesday', 'today', 'by Monday') cannot be converted to calendar dates.")
    for d in decisions:
        lines.append(f"- Decision: {d.text} (owner: {d.owner or 'not stated'})")
    for a in actions:
        extras = [f"assignee: {a.assignee or 'unassigned'}",
                  f"due: {a.due_date.isoformat() if a.due_date else 'no date given'}"]
        if a.depends_on:
            extras.append(f"blocked by: {a.depends_on}")
        lines.append(f"- Action item: {a.text} ({'; '.join(extras)})")
    for g in gaps:
        lines.append(f"- Unresolved risk [{g.risk_level}]: {g.description}")
    if not (decisions or actions or gaps):
        lines.append("- (nothing extracted)")
    return "\n".join(lines)


def meetings_overview(meetings: list[Meeting]) -> str:
    """`meetings` = all of the user's meetings, newest first."""
    completed = [m for m in meetings if m.status == MeetingStatus.completed]

    def status(m):
        return m.status.value if hasattr(m.status, "value") else m.status

    lines = [
        f"Total meetings uploaded: {len(meetings)}",
        f"Total meetings processed (completed): {len(completed)}",
        "Totals across processed meetings: "
        f"{_plural(sum(len(m.decisions) for m in completed), 'decision')}, "
        f"{_plural(sum(len(m.action_items) for m in completed), 'action item')}, "
        f"{_plural(sum(len(m.gaps) for m in completed), 'unresolved risk')}",
        "Meeting list (title | status | meeting date):",
        *[f"  - {m.title} | {status(m)} | {meeting_date_label(m)}" for m in meetings],
        "",
        "Extracted from each processed meeting:",
    ]
    for m in completed[:MAX_DIGEST_MEETINGS]:
        lines += [meeting_digest(m), ""]
    if len(completed) > MAX_DIGEST_MEETINGS:
        lines.append(f"(Only the {MAX_DIGEST_MEETINGS} most recent meetings are summarised above; "
                     f"{len(completed) - MAX_DIGEST_MEETINGS} older meetings are only searchable via excerpts. "
                     "Totals above cover every processed meeting.)")
    return "\n".join(lines).rstrip()
