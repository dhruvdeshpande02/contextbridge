"""Tests for the agent's read-only tools. No real OpenAI calls."""
import json
import uuid
from datetime import date
from unittest.mock import patch

import pytest

from app.models.action_item import ActionItem
from app.models.decision import Decision
from app.models.gap import Gap
from app.models.meeting import Meeting, MeetingStatus
from app.models.meeting_chunk import MeetingChunk
from app.models.user import User
from app.services import agent_tools
from app.services.agent_tools import TOOL_SCHEMAS, run_tool

TODAY = date(2026, 12, 27)


def _vector(i: int) -> list[float]:
    v = [0.0] * 1536
    v[i] = 1.0
    return v


def _user(db, email: str) -> User:
    user = User(email=email, hashed_password="x")
    db.add(user)
    db.flush()
    return user


def _meeting(db, user, title, actions=(), chunks=(), status=MeetingStatus.completed) -> Meeting:
    m = Meeting(user_id=user.id, title=title, raw_transcript="t", status=status, meeting_date=date(2026, 12, 1))
    m.action_items = [ActionItem(text=t, assignee=a, due_date=d) for t, a, d in actions]
    m.chunks = [MeetingChunk(chunk_index=n, text=t, embedding=_vector(i)) for n, (t, i) in enumerate(chunks)]
    db.add(m)
    db.flush()
    return m


@pytest.fixture()
def data(db_session):
    me, other = _user(db_session, "me@test.com"), _user(db_session, "other@test.com")
    mine = _meeting(db_session, me, "Launch sync",
                    actions=[("Write docs", "Priya Shah", date(2026, 12, 20)), ("Book venue", "Priya Shah", None),
                             ("Fix login", "Bob", date(2027, 1, 5)), ("Update 50% banner", "100%_real", None)],
                    chunks=[("The docs slipped because of the audit.", 0), ("Venue costs went up.", 1)])
    mine.decisions = [Decision(text="Launch in January", owner="Bob", confidence=1.0)]
    mine.gaps = [Gap(description="No rollback plan", risk_level="high")]
    theirs = _meeting(db_session, other, "Secret merger", actions=[("Sign papers", "Priya Shah", date(2026, 12, 1))],
                      chunks=[("The merger price is confidential.", 0)])
    db_session.flush()
    return {"db": db_session, "me": me.id, "mine": mine, "theirs": theirs, "user": me}


def _call(data, name, **args):
    return run_tool(data["db"], data["me"], name, json.dumps(args), today=TODAY)


def _actions(data, **overrides):
    args = {"assignee": None, "due_from": None, "due_to": None, **overrides}
    return _call(data, "list_action_items", **args)


def _texts(result):
    return [i["text"] for i in result["action_items"]]


# ── schemas ──────────────────────────────────────────────────────────────────

def test_schemas_meet_openai_strict_rules_and_never_ask_for_a_user():
    assert [t["function"]["name"] for t in TOOL_SCHEMAS] == [
        "search_transcripts", "list_action_items", "list_decisions", "list_risks", "list_meetings", "get_meeting"]
    for tool in TOOL_SCHEMAS:
        fn = tool["function"]
        params = fn["parameters"]
        assert fn["strict"] is True and fn["description"]
        assert params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])
        assert not any("user" in p for p in params["properties"])


# ── list_action_items ────────────────────────────────────────────────────────

def test_action_items_are_only_mine_and_soonest_first(data):
    r = _actions(data)
    assert _texts(r)[:2] == ["Write docs", "Fix login"]
    assert r["total"] == r["returned"] == 4
    assert "Sign papers" not in _texts(r)
    assert r["action_items"][0]["meeting_id"] == str(data["mine"].id)


def test_action_item_filters(data):
    assert set(_texts(_actions(data, assignee="priya"))) == {"Write docs", "Book venue"}
    assert _texts(_actions(data, due_to="2026-12-26")) == ["Write docs"]
    assert _texts(_actions(data, due_from="2027-01-01", due_to="2027-01-05")) == ["Fix login"]


def test_a_date_limit_does_not_hide_a_persons_other_items(data):
    data["mine"].action_items.append(ActionItem(text="Call the vendor", assignee="Bob", depends_on="Contract"))
    data["db"].flush()
    with patch.object(agent_tools, "embed_texts", return_value=[_vector(0)]):
        r = _actions(data, assignee="Bob", due_from="2026-12-27")
    assert "Call the vendor" not in _texts(r)
    assert "Call the vendor" in [i["text"] for i in r["outside_these_dates"]]
    assert r["blockers"][0]["blocked_by"] == "Contract"
    assert "outside_these_dates" not in _actions(data, due_from="2026-12-27")


def test_assignee_wildcards_are_taken_literally(data):
    assert _texts(_actions(data, assignee="%")) == ["Update 50% banner"]


def test_action_items_report_the_full_total_when_capped(data):
    with patch.object(agent_tools, "MAX_ACTION_ITEMS", 2):
        r = _actions(data)
    assert (r["total"], r["returned"]) == (4, 2)


# ── get_meeting ──────────────────────────────────────────────────────────────

def test_get_meeting_returns_what_was_extracted(data):
    r = _call(data, "get_meeting", meeting_id=str(data["mine"].id))
    assert r["decisions"] == [{"text": "Launch in January", "owner": "Bob"}]
    assert r["unresolved_risks"] == [{"description": "No rollback plan", "risk_level": "high"}]
    assert len(r["action_items"]) == 4


def test_another_users_meeting_looks_the_same_as_a_missing_one(data):
    theirs = _call(data, "get_meeting", meeting_id=str(data["theirs"].id))
    missing = _call(data, "get_meeting", meeting_id=str(uuid.uuid4()))
    assert theirs == missing and "error" in theirs


def test_unprocessed_meeting_is_explained(data):
    m = _meeting(data["db"], data["user"], "New", status=MeetingStatus.processing)
    assert "not finished processing" in _call(data, "get_meeting", meeting_id=str(m.id))["error"]


def test_items_are_counted_per_person_even_when_the_list_is_cut(data, monkeypatch):
    monkeypatch.setattr(agent_tools, "MAX_ACTION_ITEMS", 1)
    r = _actions(data)
    assert r["returned"] == 1
    assert r["total_per_assignee"] == {"Priya Shah": 2, "Bob": 1, "100%_real": 1}


# ── search_transcripts ───────────────────────────────────────────────────────

def test_search_ranks_my_excerpts_and_excludes_other_users(data):
    with patch.object(agent_tools, "embed_texts", return_value=[_vector(0)]):
        r = _call(data, "search_transcripts", query="why did docs slip?", meeting_id=None)
    assert [e["text"] for e in r["excerpts"]] == ["The docs slipped because of the audit.", "Venue costs went up."]
    assert r["excerpts"][0]["meeting_title"] == "Launch sync"


def test_search_in_one_meeting_also_shows_matches_from_my_other_meetings(data):
    _meeting(data["db"], data["user"], "Audit weekly", chunks=[("The audit ran two weeks over.", 0)])
    with patch.object(agent_tools, "embed_texts", return_value=[_vector(0)]):
        r = _call(data, "search_transcripts", query="audit", meeting_id=str(data["mine"].id))
    assert {e["meeting_title"] for e in r["excerpts"]} == {"Launch sync"}
    assert [e["text"] for e in r["from_other_meetings"]] == ["The audit ran two weeks over."]   # mine only


def test_search_scoped_to_another_users_meeting_is_refused_before_embedding(data):
    with patch.object(agent_tools, "embed_texts") as embed:
        r = _call(data, "search_transcripts", query="price?", meeting_id=str(data["theirs"].id))
    assert "error" in r
    embed.assert_not_called()


# ── errors never escape ──────────────────────────────────────────────────────

@pytest.mark.parametrize("name, arguments, expected", [
    ("delete_everything", "{}", "Unknown tool"),
    ("get_meeting", "not json", "Invalid arguments"),
    ("get_meeting", '{"meeting_id": "123"}', "meeting_id"),
    ("search_transcripts", '{"query": "  ", "meeting_id": null}', "query"),
    ("list_action_items",
     '{"assignee": null, "due_from": "next week", "due_to": null}', "due_from"),
])
def test_bad_calls_return_an_error(data, name, arguments, expected):
    assert expected in run_tool(data["db"], data["me"], name, arguments)["error"]


def test_unexpected_failure_hides_details_and_leaves_the_session_usable(data):
    with patch.object(agent_tools, "embed_texts", side_effect=RuntimeError("secret-key-123")):
        r = _call(data, "search_transcripts", query="x", meeting_id=None)
    assert "failed" in r["error"] and "secret" not in r["error"]
    assert "action_items" in _actions(data)


# ── Blockers ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def blocked(data):
    """My "Fix login" waits on the audit, which another of my meetings explains."""
    fix_login = next(a for a in data["mine"].action_items if a.text == "Fix login")
    fix_login.depends_on = "Security audit"
    _meeting(data["db"], data["user"], "Audit weekly", chunks=[("Meera owns the audit, due Friday.", 0)],
             actions=[("Finish the security audit", "Meera", date(2027, 1, 1))])
    data["theirs"].action_items.append(ActionItem(text="Pass the security audit", assignee="Eve"))
    data["db"].flush()
    return data


def _with_blockers(data, name, **args):
    with patch.object(agent_tools, "embed_texts", side_effect=lambda texts: [_vector(0) for _ in texts]) as embed:
        return _call(data, name, **args), embed


@pytest.mark.parametrize("tool", ["list_action_items", "get_meeting"])
def test_blocked_items_bring_what_my_other_meetings_say_about_the_blocker(blocked, tool):
    args = ({"meeting_id": str(blocked["mine"].id)} if tool == "get_meeting"
            else {"assignee": "Bob", "due_from": None, "due_to": None})
    result, _ = _with_blockers(blocked, tool, **args)
    [blocker] = result["blockers"]
    assert blocker["blocked_by"] == "Security audit"
    [task] = blocker["possible_matching_tasks"]   # mine only, with the owner and date
    assert (task["assignee"], task["due_date"], task["meeting_title"]) == ("Meera", "2027-01-01", "Audit weekly")
    said = [m["text"] for m in blocker["mentions"]]
    assert "Meera owns the audit, due Friday." in said
    assert not any("merger" in t for t in said)   # another user's meeting


def test_a_search_that_finds_a_blocked_task_explains_the_blocker(blocked):
    result, _ = _with_blockers(blocked, "search_transcripts", query="Who fixes the login?", meeting_id=None)
    assert [t["text"] for t in result["blocked_tasks"]] == ["Fix login"]
    assert result["blockers"][0]["possible_matching_tasks"][0]["assignee"] == "Meera"


def test_a_search_about_something_else_brings_no_blocked_tasks(blocked):
    result, _ = _with_blockers(blocked, "search_transcripts", query="catering menu", meeting_id=None)
    assert result["excerpts"] and "blocked_tasks" not in result and "blockers" not in result


def test_nothing_is_embedded_when_no_item_is_blocked(data):
    result, embed = _with_blockers(data, "get_meeting", meeting_id=str(data["mine"].id))
    assert "blockers" not in result and not embed.called


def test_blockers_are_left_out_when_there_are_too_many(blocked, monkeypatch):
    monkeypatch.setattr(agent_tools, "MAX_BLOCKERS", 0)
    result, embed = _with_blockers(blocked, "get_meeting", meeting_id=str(blocked["mine"].id))
    assert result["action_items"] and "blockers" not in result and not embed.called


def test_items_are_still_returned_if_the_blocker_lookup_fails(blocked):
    with patch.object(agent_tools, "embed_texts", side_effect=RuntimeError("OpenAI is down")):
        result = _call(blocked, "get_meeting", meeting_id=str(blocked["mine"].id))
    assert result["action_items"] and "error" not in result and "blockers" not in result


# ── Lists across meetings ────────────────────────────────────────────────────

NO_DATES = {"held_from": None, "held_to": None}


@pytest.fixture()
def two_meetings(data):
    """A second, later meeting of mine; the other user has a decision and a risk too."""
    later = _meeting(data["db"], data["user"], "Budget review")
    later.meeting_date = date(2026, 12, 15)
    later.decisions = [Decision(text="Freeze travel", owner="Priya Shah", confidence=1.0)]
    later.gaps = [Gap(description="No contingency", risk_level="medium")]
    data["theirs"].decisions = [Decision(text="Buy the rival", owner="Bob", confidence=1.0)]
    data["theirs"].gaps = [Gap(description="Merger may leak", risk_level="high")]
    data["db"].flush()
    return data


def test_lists_cover_all_my_meetings_newest_first_and_nobody_elses(two_meetings):
    r = _call(two_meetings, "list_decisions", owner=None, **NO_DATES)
    assert ([d["text"] for d in r["decisions"]], r["total"]) == (["Freeze travel", "Launch in January"], 2)
    r = _call(two_meetings, "list_risks", risk_level=None, **NO_DATES)
    assert [g["description"] for g in r["unresolved_risks"]] == ["No contingency", "No rollback plan"]
    r = _call(two_meetings, "list_meetings", **NO_DATES)
    assert [(m["meeting_title"], m["decisions"]) for m in r["meetings"]] == [("Budget review", 1), ("Launch sync", 1)]


def test_list_filters(two_meetings):
    r = _call(two_meetings, "list_decisions", owner="priya", **NO_DATES)
    assert [d["text"] for d in r["decisions"]] == ["Freeze travel"]
    r = _call(two_meetings, "list_risks", risk_level="high", **NO_DATES)
    assert [g["description"] for g in r["unresolved_risks"]] == ["No rollback plan"]
    r = _call(two_meetings, "list_meetings", held_from="2026-12-10", held_to="2026-12-31")
    assert [m["meeting_title"] for m in r["meetings"]] == ["Budget review"]
    assert (r["total_in_these_dates"], r["total"]) == (1, 2)


def test_total_counts_everything_even_when_the_list_is_cut(two_meetings, monkeypatch):
    monkeypatch.setattr(agent_tools, "MAX_ROWS", 1)
    r = _call(two_meetings, "list_meetings", **NO_DATES)
    assert (r["total"], r["returned"]) == (2, 1)


def test_unfinished_meetings_are_listed_with_their_status_but_not_their_contents(two_meetings):
    pending = _meeting(two_meetings["db"], two_meetings["user"], "Just uploaded", status=MeetingStatus.processing)
    pending.decisions = [Decision(text="Half extracted", owner=None, confidence=1.0)]
    two_meetings["db"].flush()
    r = _call(two_meetings, "list_meetings", **NO_DATES)
    assert {m["meeting_title"]: m["status"] for m in r["meetings"]}["Just uploaded"] == "processing"
    r = _call(two_meetings, "list_decisions", owner=None, **NO_DATES)
    assert "Half extracted" not in [d["text"] for d in r["decisions"]]
