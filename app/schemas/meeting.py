import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.meeting import MeetingStatus


class MeetingUpload(BaseModel):
    title: str
    raw_transcript: str
    meeting_date: date | None = None


class MeetingOut(BaseModel):
    id: uuid.UUID
    title: str
    status: MeetingStatus
    created_at: datetime
    meeting_date: date | None = None

    class Config:
        from_attributes = True


class DecisionOut(BaseModel):
    id: uuid.UUID
    text: str
    owner: str | None
    confidence: float

    class Config:
        from_attributes = True


class ActionItemOut(BaseModel):
    id: uuid.UUID
    meeting_id: uuid.UUID
    text: str
    assignee: str | None
    depends_on: str | None
    due_date: date | None = None

    class Config:
        from_attributes = True


class GapOut(BaseModel):
    id: uuid.UUID
    description: str
    risk_level: str

    class Config:
        from_attributes = True


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=8000)


class MeetingQuery(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    # Earlier turns of the conversation, oldest first. Only the most recent
    # few are used (llm.HISTORY_MESSAGES); the cap here bounds request size.
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class MeetingQueryOut(BaseModel):
    answer: str
    sources: list[uuid.UUID]


class MeetingAskOut(BaseModel):
    answer: str
    # True for a long meeting, answered from the closest excerpts only.
    partial: bool = False


class CalendarEvent(BaseModel):
    id: uuid.UUID
    type: Literal["meeting", "action", "decision", "gap"]
    title: str
    date: date
    meeting_id: uuid.UUID
    meeting_title: str
    meta: dict[str, Any] = {}


class CalendarOut(BaseModel):
    events: list[CalendarEvent]
