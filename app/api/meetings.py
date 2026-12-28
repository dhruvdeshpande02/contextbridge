import json
import logging
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, contains_eager, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import limiter
from app.models.action_item import ActionItem
from app.models.decision import Decision
from app.models.gap import Gap
from app.models.meeting import Meeting
from app.models.meeting_chunk import MeetingChunk
from app.models.user import User
from app.schemas.meeting import (
    ActionItemOut,
    CalendarEvent,
    CalendarOut,
    DecisionOut,
    GapOut,
    MeetingAskOut,
    MeetingOut,
    MeetingQuery,
    MeetingQueryOut,
    MeetingUpload,
)
from app.services.agent import AgentResult, agent_events, run_agent
from app.services.llm import answer_with_context, condense_question, embed_texts, stream_answer_with_context
from app.services.rag_context import label_chunk, meeting_digest
from app.services.retrieval import retrieve_chunks
from app.services.transcript_parser import parse_transcript
from app.tasks.process_meeting import process_meeting_task

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/meetings", tags=["meetings"])


def _sse(payload: dict) -> str:
    """One Server-Sent-Events frame carrying a JSON payload."""
    return f"data: {json.dumps(payload)}\n\n"


def _get_owned_meeting(meeting_id: uuid.UUID, db: Session, user: User) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None or meeting.user_id != user.id:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


def _check_length(transcript: str) -> None:
    limit = settings.transcript_max_chars
    if len(transcript) > limit:
        raise HTTPException(status_code=413, detail=(
            f"This transcript is too long: {len(transcript):,} characters, and the limit is {limit:,}. "
            "Split it into parts and upload each one as its own meeting."))


@router.post("/reprocess-dates", status_code=202)
def reprocess_dates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Re-queue all completed meetings that have no meeting_date so the Celery
    task re-runs extraction and populates meeting_date / action due_dates."""
    meetings = (
        db.query(Meeting)
        .filter(
            Meeting.user_id == user.id,
            Meeting.status == "completed",
            Meeting.meeting_date.is_(None),
        )
        .all()
    )
    for m in meetings:
        process_meeting_task.delay(str(m.id))
    return {"queued": len(meetings)}


@router.post("/upload", response_model=MeetingOut, status_code=201)
@limiter.limit("30/hour")
def upload_meeting(
    request: Request, payload: MeetingUpload, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    _check_length(payload.raw_transcript)
    meeting = Meeting(
        user_id=user.id,
        title=payload.title,
        raw_transcript=payload.raw_transcript,
        meeting_date=payload.meeting_date,
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)
    process_meeting_task.delay(str(meeting.id))
    return meeting


@router.post("/upload-file", response_model=MeetingOut, status_code=201)
@limiter.limit("30/hour")
async def upload_meeting_file(
    request: Request,
    title: str = Form(...),
    file: UploadFile = File(...),
    meeting_date: date | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    allowed = {"vtt", "txt", "docx"}
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported file type .{ext}. Allowed: .vtt, .txt, .docx")

    content = await file.read()
    try:
        transcript = parse_transcript(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not transcript.strip():
        raise HTTPException(status_code=400, detail="Parsed transcript is empty. Check the file contents.")
    _check_length(transcript)

    meeting = Meeting(user_id=user.id, title=title, raw_transcript=transcript, meeting_date=meeting_date)
    db.add(meeting)
    db.commit()
    db.refresh(meeting)
    process_meeting_task.delay(str(meeting.id))
    return meeting


@router.get("", response_model=list[MeetingOut])
def list_meetings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Meeting).filter(Meeting.user_id == user.id).order_by(Meeting.created_at.desc()).all()


@router.get("/{meeting_id}/decisions", response_model=list[DecisionOut])
def get_decisions(meeting_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    meeting = _get_owned_meeting(meeting_id, db, user)
    return db.query(Decision).filter(Decision.meeting_id == meeting.id).all()


@router.get("/{meeting_id}/actions", response_model=list[ActionItemOut])
def get_actions(meeting_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    meeting = _get_owned_meeting(meeting_id, db, user)
    return db.query(ActionItem).filter(ActionItem.meeting_id == meeting.id).all()


@router.get("/{meeting_id}/gaps", response_model=list[GapOut])
def get_gaps(meeting_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    meeting = _get_owned_meeting(meeting_id, db, user)
    return db.query(Gap).filter(Gap.meeting_id == meeting.id).all()


@router.get("/undated-actions", response_model=list[ActionItemOut])
def get_undated_actions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Return all action items with no due_date across all completed meetings."""
    return (
        db.query(ActionItem)
        .join(Meeting, ActionItem.meeting_id == Meeting.id)
        .filter(
            Meeting.user_id == user.id,
            Meeting.status == "completed",
            ActionItem.due_date.is_(None),
        )
        .all()
    )


@router.get("/calendar", response_model=CalendarOut)
def get_calendar(
    start: date = Query(...),
    end: date = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Anchor date = explicit meeting_date, falling back to the upload day.
    # Filtering on this expression in SQL means we only ever fetch (and
    # eager-load decisions/gaps for) meetings that actually fall in the
    # requested window, instead of loading every completed meeting and
    # discarding most of them in Python.
    anchor_date = func.coalesce(Meeting.meeting_date, func.date(Meeting.created_at))

    meetings = (
        db.query(Meeting)
        .filter(
            Meeting.user_id == user.id,
            Meeting.status == "completed",
            anchor_date >= start,
            anchor_date <= end,
        )
        .options(
            selectinload(Meeting.decisions),
            selectinload(Meeting.gaps),
        )
        .all()
    )

    events: list[CalendarEvent] = []

    for m in meetings:
        anchor = m.meeting_date or m.created_at.date()

        events.append(CalendarEvent(
            id=m.id, type="meeting", title=m.title,
            date=anchor, meeting_id=m.id, meeting_title=m.title,
        ))

        for d in m.decisions:
            events.append(CalendarEvent(
                id=d.id, type="decision", title=d.text,
                date=anchor, meeting_id=m.id, meeting_title=m.title,
                meta={"owner": d.owner, "confidence": d.confidence},
            ))

        for g in m.gaps:
            events.append(CalendarEvent(
                id=g.id, type="gap", title=g.description,
                date=anchor, meeting_id=m.id, meeting_title=m.title,
                meta={"risk_level": g.risk_level},
            ))

    # Action item due_date can fall in-range even when its parent meeting's
    # anchor date doesn't, so this is a separate query — join + contains_eager
    # pulls the parent title in the same round trip instead of a second query
    # or an in-Python lookup cache.
    action_items = (
        db.query(ActionItem)
        .join(Meeting, ActionItem.meeting_id == Meeting.id)
        .options(contains_eager(ActionItem.meeting))
        .filter(
            Meeting.user_id == user.id,
            Meeting.status == "completed",
            ActionItem.due_date.isnot(None),
            ActionItem.due_date >= start,
            ActionItem.due_date <= end,
        )
        .all()
    )
    for a in action_items:
        events.append(CalendarEvent(
            id=a.id, type="action", title=a.text,
            date=a.due_date, meeting_id=a.meeting_id,
            meeting_title=a.meeting.title,
            meta={"assignee": a.assignee, "depends_on": a.depends_on},
        ))

    events.sort(key=lambda e: e.date)
    return CalendarOut(events=events)


@router.post("/{meeting_id}/reprocess", response_model=MeetingOut, status_code=202)
def reprocess_meeting(meeting_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reset a failed meeting to pending and re-queue it for processing."""
    meeting = _get_owned_meeting(meeting_id, db, user)
    if meeting.status != "failed":
        raise HTTPException(status_code=400, detail="Only failed meetings can be reprocessed")

    # Delete stale child records so the task starts clean
    db.query(Decision).filter(Decision.meeting_id == meeting.id).delete()
    db.query(ActionItem).filter(ActionItem.meeting_id == meeting.id).delete()
    db.query(Gap).filter(Gap.meeting_id == meeting.id).delete()
    db.query(MeetingChunk).filter(MeetingChunk.meeting_id == meeting.id).delete()

    meeting.status = "pending"
    db.commit()
    db.refresh(meeting)

    process_meeting_task.delay(str(meeting.id))
    return meeting


@router.get("/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get_owned_meeting(meeting_id, db, user)


# ── Q&A (RAG) ────────────────────────────────────────────────────────────────
#
# A question about one meeting is answered from its extracted summary plus:
#   - the whole transcript, when it is short enough to send, or
#   - for a longer one, the closest excerpts from a vector search. That can miss
#     things, so the answer is marked `partial` and the page says so.
# A follow-up is first rewritten as a standalone question (condense_question),
# used for the search and to tell the answer model what the follow-up means.


def _history(payload: MeetingQuery) -> list[dict]:
    return [t.model_dump() for t in payload.history]


def _meeting_context(db: Session, payload: MeetingQuery, meeting: Meeting) -> tuple[str, list[str], bool]:
    """Returns (standalone question, labelled text to answer from, whether that is only part of the meeting)."""
    standalone = condense_question(payload.question, _history(payload))
    transcript = meeting.raw_transcript or ""
    if len(transcript) <= settings.whole_transcript_max_chars:
        return standalone, [label_chunk(transcript, meeting)] if transcript.strip() else [], False
    [query_embedding] = embed_texts([standalone])
    chunks = retrieve_chunks(db, query_embedding, meeting_id=meeting.id, k=settings.long_meeting_top_k)
    chunks.sort(key=lambda c: c.chunk_index)   # as spoken, so a changed plan reads in the right order
    return standalone, [label_chunk(c.text, meeting) for c in chunks], True


def _completed_meeting(meeting_id: uuid.UUID, db: Session, user: User) -> Meeting:
    meeting = _get_owned_meeting(meeting_id, db, user)
    if meeting.status != "completed":
        raise HTTPException(status_code=400, detail="Meeting is not yet processed")
    return meeting


@router.post("/{meeting_id}/ask", response_model=MeetingAskOut)
@limiter.limit("20/minute")
def ask_meeting(
    request: Request,
    meeting_id: uuid.UUID,
    payload: MeetingQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    meeting = _completed_meeting(meeting_id, db, user)
    standalone, context, partial = _meeting_context(db, payload, meeting)
    if not context:
        return MeetingAskOut(answer="No content found for this meeting.")

    answer = answer_with_context(payload.question, context,
                                 metadata=meeting_digest(meeting), history=_history(payload),
                                 interpreted=standalone)
    return MeetingAskOut(answer=answer, partial=partial)


@router.post("/{meeting_id}/ask/stream")
@limiter.limit("20/minute")
def ask_meeting_stream(
    request: Request,
    meeting_id: uuid.UUID,
    payload: MeetingQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    meeting = _completed_meeting(meeting_id, db, user)
    standalone, context, partial = _meeting_context(db, payload, meeting)
    metadata = meeting_digest(meeting)
    history = _history(payload)

    def event_stream():
        if not context:
            yield _sse({"type": "token", "text": "No content found for this meeting."})
            yield _sse({"type": "done"})
            return
        if partial:
            yield _sse({"type": "partial"})
        try:
            for token in stream_answer_with_context(payload.question, context, metadata=metadata,
                                                    history=history, interpreted=standalone):
                yield _sse({"type": "token", "text": token})
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})
        yield _sse({"type": "done"})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# Questions across all meetings go to the agent, which looks up what it needs
# instead of being handed a fixed set of excerpts.

NO_MEETINGS = "No processed meetings found to search yet."


def _has_completed_meeting(db: Session, user: User) -> bool:
    return db.query(Meeting.id).filter(Meeting.user_id == user.id, Meeting.status == "completed").first() is not None


@router.post("/query", response_model=MeetingQueryOut)
@limiter.limit("20/minute")
def query_meetings(request: Request, payload: MeetingQuery, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not _has_completed_meeting(db, user):
        return MeetingQueryOut(answer=NO_MEETINGS, sources=[])
    result = run_agent(db, user.id, payload.question, _history(payload))
    return MeetingQueryOut(answer=result.answer, sources=result.sources)


@router.post("/query/stream")
@limiter.limit("20/minute")
def query_meetings_stream(request: Request, payload: MeetingQuery, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Read now: FastAPI closes the session before the stream starts.
    user_id, ready, history = user.id, _has_completed_meeting(db, user), _history(payload)

    def event_stream():
        if not ready:
            yield _sse({"type": "sources", "sources": []})
            yield _sse({"type": "token", "text": NO_MEETINGS})
            yield _sse({"type": "done"})
            return
        try:
            for event in agent_events(db, user_id, payload.question, history):
                if isinstance(event, AgentResult):
                    yield _sse({"type": "sources", "sources": event.sources})
                    yield _sse({"type": "token", "text": event.answer})
                else:
                    yield _sse({"type": "step", "tool": event})
        except Exception:
            logger.exception("Agent failed")
            yield _sse({"type": "error", "message": "The answer didn't come through. Ask again."})
        finally:
            db.close()   # the agent's lookups reopened it, so hand the connection back
        yield _sse({"type": "done"})

    return StreamingResponse(event_stream(), media_type="text/event-stream")
