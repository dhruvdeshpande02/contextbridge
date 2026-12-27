"""
Vector retrieval for RAG — the single place that decides which transcript
chunks a question gets to see. Used by the Q&A routes and by the eval
harness, so the evals measure exactly what production runs.
"""
import uuid

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.meeting import Meeting
from app.models.meeting_chunk import MeetingChunk


def retrieve_chunks(
    db: Session,
    query_embedding: list[float],
    *,
    meeting_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    k: int | None = None,
) -> list[MeetingChunk]:
    """
    Return the k chunks closest to `query_embedding` by cosine distance,
    best first. Scope with `meeting_id` (single-meeting ask) or `user_id`
    (cross-meeting query, every meeting that user owns) — exactly one.
    """
    if (meeting_id is None) == (user_id is None):
        raise ValueError("Pass exactly one of meeting_id or user_id")

    query = db.query(MeetingChunk)
    if meeting_id is not None:
        query = query.filter(MeetingChunk.meeting_id == meeting_id)
    else:
        query = query.join(Meeting, MeetingChunk.meeting_id == Meeting.id).filter(Meeting.user_id == user_id)

    return (
        query.order_by(MeetingChunk.embedding.cosine_distance(query_embedding))
        .limit(k if k is not None else settings.retrieval_top_k)
        .all()
    )
