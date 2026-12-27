"""The Celery task itself, run directly with OpenAI faked."""
from unittest.mock import patch

import pytest

from app.models.action_item import ActionItem
from app.models.decision import Decision
from app.models.gap import Gap
from app.models.meeting import Meeting, MeetingStatus
from app.models.meeting_chunk import MeetingChunk
from app.models.user import User
from app.tasks import process_meeting as task

CHILD_MODELS = (Decision, ActionItem, Gap, MeetingChunk)


def _extraction(label: str) -> dict:
    return {
        "meeting_date": None,
        "decisions": [{"text": f"decision {label}", "owner": None, "confidence": 0.9}],
        "action_items": [{"text": f"action {label}", "assignee": None, "depends_on": None, "due_date": None}],
        "gaps": [{"description": f"gap {label}", "risk_level": "low"}],
    }


@pytest.fixture()
def meeting(db_session):
    user = User(email="worker@test.com", hashed_password="x")
    db_session.add(user)
    db_session.flush()
    m = Meeting(user_id=user.id, title="Sync", raw_transcript="Alice: hello", status=MeetingStatus.pending)
    db_session.add(m)
    db_session.commit()
    return m


def _run(db_session, meeting_id, *, extraction=None):
    with patch.object(task, "SessionLocal", return_value=db_session), \
         patch.object(db_session, "close"), \
         patch.object(task, "extract_meeting_intelligence", return_value=extraction), \
         patch.object(task, "embed_texts", side_effect=lambda texts: [[0.0] * 1536 for _ in texts]):
        task.process_meeting_task(str(meeting_id))


def _counts(db_session, meeting_id):
    return [db_session.query(M).filter(M.meeting_id == meeting_id).count() for M in CHILD_MODELS]


def test_processing_twice_replaces_rows_instead_of_duplicating(db_session, meeting):
    mid = meeting.id
    _run(db_session, mid, extraction=_extraction("first"))
    assert _counts(db_session, mid) == [1, 1, 1, 1]

    _run(db_session, mid, extraction=_extraction("second"))
    assert _counts(db_session, mid) == [1, 1, 1, 1]
    assert db_session.query(ActionItem).filter_by(meeting_id=mid).one().text == "action second"
    assert db_session.get(Meeting, mid).status == MeetingStatus.completed


def test_reprocessing_leaves_other_meetings_alone(db_session, meeting):
    mid = meeting.id
    other = Meeting(user_id=meeting.user_id, title="Other", raw_transcript="Bob: hi", status=MeetingStatus.pending)
    db_session.add(other)
    db_session.commit()
    oid = other.id
    _run(db_session, oid, extraction=_extraction("other"))
    _run(db_session, mid, extraction=_extraction("a"))
    _run(db_session, mid, extraction=_extraction("b"))
    assert _counts(db_session, oid) == [1, 1, 1, 1]
