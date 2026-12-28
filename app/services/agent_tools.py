"""
Read-only tools the agent can call. Two things are exported:

  * TOOL_SCHEMAS - what the model sees (passed as `tools=` to OpenAI)
  * run_tool     - what the agent loop calls when the model asks for a tool

Rules:
  * user_id comes from the logged-in session, never from the model, so no
    argument the model invents can reach another user's meetings.
  * run_tool never raises. Bad arguments or a failed call come back as
    {"error": ...}, which the model can read and react to.
"""
from __future__ import annotations

import logging
import re
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from typing import Literal

from openai import pydantic_function_tool
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session, contains_eager, selectinload

from app.models.action_item import ActionItem
from app.models.decision import Decision
from app.models.gap import Gap
from app.models.meeting import Meeting, MeetingStatus
from app.services.llm import embed_texts
from app.services.rag_context import meeting_date_label
from app.services.retrieval import retrieve_chunks

logger = logging.getLogger(__name__)

# Keeps one tool result from flooding the model's context.
MAX_ACTION_ITEMS = 50
MAX_ROWS = 50   # the same, for the other lists
# Blockers are looked up automatically only when a result has this many or fewer,
# so a broad list doesn't drag in excerpts nobody asked about.
MAX_BLOCKERS = 3
BLOCKER_EXCERPTS = 3
BLOCKER_TASKS = 3
SEARCH_BLOCKED_TASKS = 2   # blocked tasks shown with a search


class ToolError(Exception):
    """A problem worth explaining to the model, e.g. an unknown meeting."""


# ── Arguments ────────────────────────────────────────────────────────────────
# OpenAI's strict mode needs every field present, so optional ones are nullable
# rather than having defaults. IDs and dates are plain strings in the schema
# and are checked by the validators below.

def _check_uuid(value: str | None) -> str | None:
    if value is not None:
        uuid.UUID(value)
    return value


def _check_date(value: str | None) -> str | None:
    if value is not None:
        date.fromisoformat(value)
    return value


class SearchTranscripts(BaseModel):
    query: str = Field(description="What to look for, as a full question or phrase.")
    meeting_id: str | None = Field(
        description="Null searches all meetings, which is usually right because topics carry over from one meeting to "
                    "another. Set an id only when the question is about that one meeting.")

    _uuid = field_validator("meeting_id")(_check_uuid)

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must not be empty")
        return value


class ListActionItems(BaseModel):
    assignee: str | None = Field(description="Full or partial name of the person. Null means anyone.")
    due_from: str | None = Field(description="Earliest due date, YYYY-MM-DD. Null, meaning no lower limit, unless the question gives dates.")
    due_to: str | None = Field(description="Latest due date, YYYY-MM-DD. Null, meaning no upper limit, unless the question gives dates.")

    _dates = field_validator("due_from", "due_to")(_check_date)


class ListMeetings(BaseModel):
    held_from: str | None = Field(description="Earliest meeting date, YYYY-MM-DD. Null unless the question names a period.")
    held_to: str | None = Field(description="Latest meeting date, YYYY-MM-DD. Null unless the question names a period.")

    _dates = field_validator("held_from", "held_to")(_check_date)


class ListDecisions(ListMeetings):
    owner: str | None = Field(description="Full or partial name of the person who owns the decision. Null means anyone.")


class ListRisks(ListMeetings):
    risk_level: Literal["low", "medium", "high"] | None = Field(description="Null means every level.")


class GetMeeting(BaseModel):
    meeting_id: str = Field(description="A meeting id from another tool's result.")

    _uuid = field_validator("meeting_id")(_check_uuid)


# ── Tools ────────────────────────────────────────────────────────────────────

def _meeting_ref(meeting: Meeting) -> dict:
    return {"meeting_id": str(meeting.id), "meeting_title": meeting.title,
            "meeting_date": meeting_date_label(meeting)}


def _action_item(item: ActionItem) -> dict:
    return {"action_item_id": str(item.id), "text": item.text, "assignee": item.assignee,
            "due_date": item.due_date.isoformat() if item.due_date else None, "blocked_by": item.depends_on}


def _owned_meeting(db: Session, user_id: uuid.UUID, meeting_id: str) -> Meeting:
    meeting = db.get(Meeting, uuid.UUID(meeting_id))
    # Same message either way, so it never reveals that someone else's id exists.
    if meeting is None or meeting.user_id != user_id:
        raise ToolError("No meeting with that id. Use an id returned by another tool.")
    if meeting.status != MeetingStatus.completed:
        raise ToolError("That meeting has not finished processing.")
    return meeting


def _key_words(text: str) -> set[str]:
    """Word beginnings, so "approval" and "approved" count as the same word."""
    return {w[:5] for w in re.findall(r"\w{4,}", text.lower())}


def _tasks_like(blocker: str, tasks: list[ActionItem]) -> list[dict]:
    """The action items sharing the most words with a blocker. One of them is
    often the blocker itself, with the owner and date the blocker lacks."""
    wanted = _key_words(blocker)
    scored = [(len(wanted & _key_words(t.text)), t) for t in tasks if t.depends_on != blocker]
    best = sorted((s for s in scored if s[0]), key=lambda s: -s[0])[:BLOCKER_TASKS]
    return [{"text": t.text, "assignee": t.assignee, "due_date": t.due_date.isoformat() if t.due_date else None,
             **_meeting_ref(t.meeting)} for _, t in best]


def _blocker_mentions(db: Session, user_id: uuid.UUID, items: list[ActionItem]) -> dict:
    """What was said, in any meeting, about whatever these items are waiting for.

    A blocker is stored only as a phrase ("Security review"). Its owner, date
    and reason usually sit in another meeting, and the model often doesn't go
    and look, so fetch them along with the item.
    """
    blockers = list(dict.fromkeys(i.depends_on for i in items if i.depends_on))
    if not 0 < len(blockers) <= MAX_BLOCKERS:
        return {}
    try:
        embeddings = embed_texts(blockers)
    except Exception:
        logger.exception("Could not look up blockers")   # the items are still worth returning
        return {}
    tasks = (db.query(ActionItem).join(ActionItem.meeting).options(contains_eager(ActionItem.meeting))
             .filter(Meeting.user_id == user_id, Meeting.status == MeetingStatus.completed)
             .order_by(Meeting.created_at.desc()).all())
    return {"blockers": [
        {"blocked_by": blocker,
         "possible_matching_tasks": _tasks_like(blocker, tasks),
         "note": "If asked about this blocker, say who has it, by when, and why it is delayed, as far as is known.",
         "mentions": [
            {**_meeting_ref(c.meeting), "text": c.text}
            for c in retrieve_chunks(db, embedding, user_id=user_id, k=BLOCKER_EXCERPTS)]}
        for blocker, embedding in zip(blockers, embeddings)
    ]}


def _blocked_tasks(db: Session, user_id: uuid.UUID, query: str, chunks) -> dict:
    """Blocked tasks a search is about, with what is known about each blocker.

    An excerpt saying "I'm waiting for the photos" looks like a full answer, so
    the model stops there. Bring the photos' owner, date and reason along.
    """
    wanted = _key_words(query)
    items = (db.query(ActionItem).join(ActionItem.meeting).options(contains_eager(ActionItem.meeting))
             .filter(Meeting.user_id == user_id, ActionItem.depends_on.isnot(None),
                     ActionItem.meeting_id.in_({c.meeting_id for c in chunks})).order_by(ActionItem.id).all())
    scored = [(len(wanted & _key_words(f"{i.assignee or ''} {i.text} {i.depends_on}")), i) for i in items]
    best = [i for score, i in sorted(scored, key=lambda s: -s[0]) if score][:SEARCH_BLOCKED_TASKS]
    if not best:
        return {}
    return {"blocked_tasks": [{**_action_item(i), **_meeting_ref(i.meeting)} for i in best],
            **_blocker_mentions(db, user_id, best)}


def _search_transcripts(db: Session, user_id: uuid.UUID, args: SearchTranscripts, today: date) -> dict:
    def excerpts(chunks):
        return [{**_meeting_ref(c.meeting), "text": c.text} for c in chunks]

    meeting = _owned_meeting(db, user_id, args.meeting_id) if args.meeting_id else None
    [embedding] = embed_texts([args.query])
    everywhere = retrieve_chunks(db, embedding, user_id=user_id)
    if meeting is None:
        return {"excerpts": excerpts(everywhere), **_blocked_tasks(db, user_id, args.query, everywhere)}
    # The model often searches only the meeting that raised a topic, when the
    # answer was given in a later one. Show it the best matches from elsewhere too.
    return {"excerpts": excerpts(retrieve_chunks(db, embedding, meeting_id=meeting.id)),
            "from_other_meetings": excerpts(c for c in everywhere if c.meeting_id != meeting.id),
            **_blocked_tasks(db, user_id, args.query, everywhere)}


def _list_action_items(db: Session, user_id: uuid.UUID, args: ListActionItems, today: date) -> dict:
    query = (
        db.query(ActionItem)
        .join(Meeting, ActionItem.meeting_id == Meeting.id)
        .options(contains_eager(ActionItem.meeting))
        .filter(Meeting.user_id == user_id, Meeting.status == MeetingStatus.completed)
    )
    if args.assignee:
        query = query.filter(ActionItem.assignee.icontains(args.assignee.strip(), autoescape=True))
    any_date = query.count()
    everything = query
    if args.due_from:
        query = query.filter(ActionItem.due_date >= date.fromisoformat(args.due_from))
    if args.due_to:
        query = query.filter(ActionItem.due_date <= date.fromisoformat(args.due_to))

    total = query.count()
    # Counted here because the model miscounts long lists.
    per_person = Counter()
    for assignee, n in query.with_entities(ActionItem.assignee, func.count()).group_by(ActionItem.assignee):
        per_person[assignee or "unassigned"] += n
    items = query.order_by(ActionItem.due_date.asc().nulls_last(), ActionItem.id).limit(MAX_ACTION_ITEMS).all()
    # The model often adds a date limit nobody asked for, which would silently hide some of a person's tasks.
    left_out = []
    if args.assignee and total < any_date:
        shown = {i.id for i in items}
        left_out = [i for i in everything.order_by(ActionItem.id).limit(MAX_ACTION_ITEMS).all() if i.id not in shown]
    return {
        "today": today.isoformat(),
        "total": total,
        **({"total_without_the_date_limits": any_date} if args.due_from or args.due_to else {}),
        "returned": len(items),
        "total_per_assignee": dict(per_person.most_common()),
        # Without this the model reports past-due items as unfinished.
        "note": "Completion is not tracked: a past due date does not mean the item was late, postponed or not done.",
        "action_items": [{**_action_item(i), **_meeting_ref(i.meeting)} for i in items],
        **({"outside_these_dates": [{**_action_item(i), **_meeting_ref(i.meeting)} for i in left_out]}
           if left_out else {}),
        **_blocker_mentions(db, user_id, items + left_out),
    }


# A meeting without a known date counts as held on its upload day, as on the calendar.
_HELD_ON = func.coalesce(Meeting.meeting_date, func.date(Meeting.created_at))


def _my_meetings(query, user_id: uuid.UUID, args: ListMeetings):
    """Limit a query that includes Meeting to this user and the dates asked for."""
    query = query.filter(Meeting.user_id == user_id)
    if args.held_from:
        query = query.filter(_HELD_ON >= date.fromisoformat(args.held_from))
    if args.held_to:
        query = query.filter(_HELD_ON <= date.fromisoformat(args.held_to))
    return query


def _newest(query, key: str, to_dict) -> dict:
    total = query.count()
    rows = query.order_by(_HELD_ON.desc(), Meeting.created_at.desc()).limit(MAX_ROWS).all()
    return {"total": total, "returned": len(rows), key: [to_dict(row) for row in rows]}


def _list_meetings(db: Session, user_id: uuid.UUID, args: ListMeetings, today: date) -> dict:
    query = _my_meetings(db.query(Meeting), user_id, args).options(
        selectinload(Meeting.decisions), selectinload(Meeting.action_items), selectinload(Meeting.gaps))
    # The model sometimes adds a date range nobody asked for, so `total` is always the overall one.
    everything = db.query(Meeting).filter(Meeting.user_id == user_id).count()
    result = _newest(query, "meetings", lambda m: {
        **_meeting_ref(m), "status": m.status.value, "decisions": len(m.decisions),
        "action_items": len(m.action_items), "unresolved_risks": len(m.gaps)})
    if args.held_from or args.held_to:
        result["total_in_these_dates"] = result.pop("total")
    return {"total": everything, **result}


def _list_decisions(db: Session, user_id: uuid.UUID, args: ListDecisions, today: date) -> dict:
    query = _my_meetings(db.query(Decision).join(Decision.meeting), user_id, args).options(
        contains_eager(Decision.meeting)).filter(Meeting.status == MeetingStatus.completed)
    if args.owner:
        query = query.filter(Decision.owner.icontains(args.owner.strip(), autoescape=True))
    return _newest(query, "decisions", lambda d: {"text": d.text, "owner": d.owner, **_meeting_ref(d.meeting)})


def _list_risks(db: Session, user_id: uuid.UUID, args: ListRisks, today: date) -> dict:
    query = _my_meetings(db.query(Gap).join(Gap.meeting), user_id, args).options(
        contains_eager(Gap.meeting)).filter(Meeting.status == MeetingStatus.completed)
    if args.risk_level:
        query = query.filter(Gap.risk_level == args.risk_level)
    return _newest(query, "unresolved_risks", lambda g: {
        "description": g.description, "risk_level": g.risk_level, **_meeting_ref(g.meeting)})


def _get_meeting(db: Session, user_id: uuid.UUID, args: GetMeeting, today: date) -> dict:
    meeting = _owned_meeting(db, user_id, args.meeting_id)
    return {
        **_meeting_ref(meeting),
        "decisions": [{"text": d.text, "owner": d.owner} for d in meeting.decisions],
        "action_items": [_action_item(a) for a in meeting.action_items],
        "unresolved_risks": [{"description": g.description, "risk_level": g.risk_level} for g in meeting.gaps],
        **_blocker_mentions(db, user_id, meeting.action_items),
    }


# ── Registry ─────────────────────────────────────────────────────────────────

_TOOLS = {
    "search_transcripts": (
        SearchTranscripts, _search_transcripts,
        "Search what was said in the user's meetings. Best for reasons, details and quotes."),
    "list_action_items": (
        ListActionItems, _list_action_items,
        "List action items extracted from the user's meetings, soonest due first. Best for who owes what and "
        "when. `total` and `total_per_assignee` count everything that matches, even when fewer are returned."),
    "list_decisions": (
        ListDecisions, _list_decisions,
        "List decisions from all the user's meetings, newest first. Best for what someone decided or owns."),
    "list_risks": (
        ListRisks, _list_risks,
        "List unresolved risks from all the user's meetings, newest first."),
    "list_meetings": (
        ListMeetings, _list_meetings,
        "List the user's meetings, newest first, with how much came out of each. Best for which meetings there "
        "were, how many, and the latest one."),
    "get_meeting": (
        GetMeeting, _get_meeting,
        "Get one meeting's decisions, action items and unresolved risks."),
}

TOOL_SCHEMAS = [
    pydantic_function_tool(args_model, name=name, description=description)
    for name, (args_model, _, description) in _TOOLS.items()
]


def run_tool(db: Session, user_id: uuid.UUID, name: str, arguments: str, today: date | None = None) -> dict:
    """Run one tool call. `arguments` is the raw JSON string from the model."""
    if name not in _TOOLS:
        return {"error": f"Unknown tool '{name}'. Available: {', '.join(_TOOLS)}."}
    args_model, function, _ = _TOOLS[name]
    try:
        args = args_model.model_validate_json(arguments)
        return function(db, user_id, args, today or datetime.now(timezone.utc).date())
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in exc.errors())
        return {"error": f"Invalid arguments. {problems}"}
    except ToolError as exc:
        return {"error": str(exc)}
    except Exception:
        # Details go to the log, not to the model (and from there to the user).
        logger.exception("Agent tool %s failed", name)
        db.rollback()
        return {"error": f"{name} failed. Try again or answer without it."}
