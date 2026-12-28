"""
Size limits: which transcripts are refused, and which are sent whole when a
question is asked about one meeting. Limits are lowered so the texts stay small.
"""
import json
import uuid
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.models.meeting import Meeting, MeetingStatus
from app.models.meeting_chunk import MeetingChunk

LINES = ["Alice: Launch is on the first of March.", "Bob: The printer closed down.", "Alice: Launch moves to April."]
TRANSCRIPT = "\n".join(LINES)


# ── Upload ───────────────────────────────────────────────────────────────────

def _paste(client, headers, text):
    return client.post("/meetings/upload", json={"title": "T", "raw_transcript": text}, headers=headers)


def _file(client, headers, text):
    return client.post("/meetings/upload-file", data={"title": "T"},
                       files={"file": ("t.txt", text.encode(), "text/plain")}, headers=headers)


@pytest.mark.parametrize("upload", [_paste, _file])
def test_upload_accepts_the_limit_and_refuses_one_more(client, auth_headers, db_session, monkeypatch, upload):
    monkeypatch.setattr(settings, "transcript_max_chars", 1000)
    assert upload(client, auth_headers, "a" * 1000).status_code == 201

    res = upload(client, auth_headers, "a" * 1001)
    assert res.status_code == 413
    assert "1,001 characters" in res.json()["detail"] and "1,000" in res.json()["detail"]
    assert db_session.query(Meeting).count() == 1   # the refused one is not saved


# ── Questions about one meeting ──────────────────────────────────────────────

@pytest.fixture()
def meeting_id(client, auth_headers, db_session):
    mid = _paste(client, auth_headers, TRANSCRIPT).json()["id"]
    db_session.get(Meeting, uuid.UUID(mid)).status = MeetingStatus.completed
    for i, line in enumerate(LINES):   # the last line is the closest match to the question
        db_session.add(MeetingChunk(meeting_id=uuid.UUID(mid), chunk_index=i, text=line,
                                    embedding=[1.0, 2.0 - i] + [0.0] * 1534))
    db_session.commit()
    return mid


def _ask(client, headers, mid):
    with patch("app.api.meetings.embed_texts", return_value=[[1.0] + [0.0] * 1535]) as embed, \
         patch("app.api.meetings.answer_with_context", return_value="April.") as answer:
        res = client.post(f"/meetings/{mid}/ask", json={"question": "When is the launch?"}, headers=headers)
    assert res.status_code == 200
    return res.json(), answer.call_args.args[1], embed


def test_a_meeting_up_to_the_limit_is_sent_whole_without_a_search(client, auth_headers, meeting_id, monkeypatch):
    monkeypatch.setattr(settings, "whole_transcript_max_chars", len(TRANSCRIPT))
    body, [context], embed = _ask(client, auth_headers, meeting_id)
    assert TRANSCRIPT in context and context.startswith('[Meeting: "T"')
    assert body == {"answer": "April.", "partial": False}
    assert not embed.called


def test_a_longer_meeting_sends_the_closest_excerpts_in_spoken_order(client, auth_headers, meeting_id, monkeypatch):
    monkeypatch.setattr(settings, "whole_transcript_max_chars", len(TRANSCRIPT) - 1)
    monkeypatch.setattr(settings, "long_meeting_top_k", 2)
    body, context, embed = _ask(client, auth_headers, meeting_id)
    assert [c.split("\n", 1)[1] for c in context] == LINES[1:]
    assert body["partial"] is True
    embed.assert_called_once()


@pytest.mark.parametrize("limit, partial", [(10_000, False), (10, True)])
def test_the_page_is_told_when_an_answer_is_partial(client, auth_headers, meeting_id, monkeypatch, limit, partial):
    monkeypatch.setattr(settings, "whole_transcript_max_chars", limit)
    with patch("app.api.meetings.embed_texts", return_value=[[1.0] + [0.0] * 1535]), \
         patch("app.api.meetings.stream_answer_with_context", return_value=iter(["April."])):
        res = client.post(f"/meetings/{meeting_id}/ask/stream", json={"question": "When?"}, headers=auth_headers)
    types = [json.loads(line[6:])["type"] for line in res.text.splitlines() if line.startswith("data: ")]
    assert types == (["partial"] if partial else []) + ["token", "done"]
