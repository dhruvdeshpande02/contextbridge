"""Reading a long or busy transcript in parts, with OpenAI faked."""
import json
import re
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import settings
from app.services import llm
from app.services.chunking import split_into_parts

TASK = re.compile(r"TASK\((.+?)\)")


def _result(tasks=(), decisions=(), gaps=(), meeting_date=None):
    return {
        "meeting_date": meeting_date,
        "action_items": [{"text": t, "assignee": None, "depends_on": None, "due_phrase": None, "due_date": None} | extra
                         for t, extra in tasks],
        "decisions": [{"text": d, "owner": None, "confidence": 1.0} for d in decisions],
        "gaps": [{"description": g, "risk_level": "low"} for g in gaps],
    }


@pytest.fixture()
def model(monkeypatch):
    """A model that finds TASK(...) but, like the real one, never lists more than 12."""
    calls = []

    def read(text, reference_date):
        calls.append((text, reference_date))
        found = TASK.findall(text.rpartition("Extract from here on.]")[2])[:12]
        return _result(tasks=[(t, {}) for t in found], meeting_date="2026-06-01" if "1 June" in text else None)

    monkeypatch.setattr(llm, "_extract_part", read)
    monkeypatch.setattr(llm, "_alike_pairs", lambda items: [])
    monkeypatch.setattr(llm, "_find_risks", lambda text, reference_date: [])
    return calls


def _talk(lines, task_every):
    return "\n".join(f"Ana: TASK(job {n}) " + "x" * 80 if n % task_every == 0 else "Ben: " + "small talk " * 9 for n in range(lines))


def _saved(result):
    return [i["text"] for i in result["action_items"]]


# ── Splitting ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["", "one line", _talk(500, 7), "word " * 9000, "x" * 30_000, "a\r\n" * 9000],
                         ids=["empty", "short", "talk", "no line breaks", "no spaces", "windows lines"])
def test_splitting_loses_nothing_and_keeps_parts_small(text):
    parts = split_into_parts(text, 5000)
    assert "".join(parts) == text
    assert max(map(len, parts)) < 5000 * 1.5
    assert len(text) <= 5000 or min(map(len, parts)) > 1000


def test_splitting_keeps_lines_whole():
    text = _talk(500, 7)
    assert all(part.endswith("\n") for part in split_into_parts(text, 5000)[:-1])


# ── Reading in parts ──────────────────────────────────────────────────────────

def test_ordinary_short_meeting_is_one_call(model):
    text = _talk(40, 8)
    assert len(_saved(llm.extract_meeting_intelligence(text))) == 5
    assert [t for t, _ in model] == [text]


def test_long_meeting_keeps_every_task_in_order(model):
    text = _talk(900, 10)
    assert len(text) > 5 * settings.extraction_part_chars
    assert _saved(llm.extract_meeting_intelligence(text)) == [f"job {n}" for n in range(0, 900, 10)]


def test_short_but_busy_meeting_is_read_again_in_halves(model):
    text = _talk(60, 3)
    assert len(text) < settings.extraction_part_chars
    assert _saved(llm.extract_meeting_intelligence(text)) == [f"job {n}" for n in range(0, 60, 3)]


def test_splitting_stops_at_small_parts(model):
    llm.extract_meeting_intelligence("TASK(a) " * 400)
    assert len(model) == 1


def test_later_parts_get_the_date_said_at_the_start(model):
    result = llm.extract_meeting_intelligence("Ana: it is 1 June.\n" + _talk(300, 50))
    assert result["meeting_date"] == "2026-06-01"
    assert model[0][1] is None and {d for _, d in model[1:]} == {date(2026, 6, 1)}


def test_the_users_date_is_used_for_every_part(model):
    llm.extract_meeting_intelligence("Ana: it is 1 June.\n" + _talk(300, 50), reference_date=date(2026, 5, 5))
    assert {d for _, d in model} == {date(2026, 5, 5)}


# ── Dropping what was said twice or changed ───────────────────────────────────

def _drop(monkeypatch, merged, verdicts):
    """Run the merge with the pairs and verdicts given as {(a, b): verdict}."""
    monkeypatch.setattr(llm, "_alike_pairs", lambda items: list(verdicts))
    monkeypatch.setattr(llm, "_judge_pairs", lambda items, pairs: [verdicts[p] for p in pairs])
    return llm._drop_outdated(merged)


def test_repeated_task_is_saved_once_with_all_its_details(monkeypatch):
    merged = _result(tasks=[("Test the pump", {"assignee": "Ana", "due_phrase": "by 9 June", "due_date": "2026-06-09"}),
                            ("Test pump", {})])
    [task] = _drop(monkeypatch, merged, {(0, 1): "repeated"})["action_items"]
    assert (task["text"], task["assignee"], task["due_date"]) == ("Test pump", "Ana", "2026-06-09")


def test_changed_task_keeps_the_new_version_and_not_the_old_deadline(monkeypatch):
    merged = _result(tasks=[("Run training", {"assignee": "Ana", "due_date": "2026-06-09"}), ("Run training later", {})])
    [task] = _drop(monkeypatch, merged, {(0, 1): "changed"})["action_items"]
    assert (task["text"], task["assignee"], task["due_date"]) == ("Run training later", "Ana", None)


def test_settled_risk_goes_and_its_task_stays(monkeypatch):
    merged = _result(tasks=[("Test the pump", {})], gaps=["Nobody owns testing the pump", "No budget"])
    out = _drop(monkeypatch, merged, {(0, 2): "settled"})
    assert _saved(out) == ["Test the pump"] and [g["description"] for g in out["gaps"]] == ["No budget"]


@pytest.mark.parametrize("verdict", ["different", "settled", "changed"])
def test_a_decision_is_not_replaced_by_a_task_unless_repeated(monkeypatch, verdict):
    merged = _result(tasks=[("Order blue paint", {})], decisions=["The door will be blue"])
    out = _drop(monkeypatch, merged, {(0, 1): verdict})
    assert len(out["decisions"]) == len(out["action_items"]) == 1


def test_a_dropped_item_never_takes_another_one_with_it(monkeypatch):
    merged = _result(tasks=[("a", {}), ("b", {}), ("c", {})])
    assert _saved(_drop(monkeypatch, merged, {(0, 1): "repeated", (0, 2): "repeated"})) == ["b", "c"]


def test_everything_is_kept_if_the_check_fails(monkeypatch):
    def fail(items):
        raise RuntimeError("OpenAI is down")
    monkeypatch.setattr(llm, "_alike_pairs", fail)
    merged = _result(tasks=[("a", {}), ("a", {})])
    assert _saved(llm._drop_outdated(merged)) == ["a", "a"]


def test_only_similar_items_are_compared(monkeypatch):
    vectors = {"a": [1.0, 0.0], "a again": [0.9, 0.436], "other": [0.0, 1.0]}
    monkeypatch.setattr(llm, "embed_texts", lambda texts: [vectors[t] for t in texts])
    items = [("action_items", {"text": t}) for t in vectors]
    assert llm._alike_pairs(items) == [(0, 1)]


# ── Risks are read separately, from the whole transcript ──

def test_risks_come_from_the_separate_read_without_those_dealt_with(monkeypatch):
    monkeypatch.setattr(llm, "_extract_part", lambda text, reference_date: _result(gaps=["Seen in one part"]))
    candidate = {"facts": "", "dealt_with_by": None, "risk_level": "high"}
    reply = MagicMock()
    reply.choices[0].message.content = json.dumps({"dates": [], "candidates": [
        {**candidate, "description": "The licence ends before the launch", "still_open": True},
        {**candidate, "description": "Somebody took this on", "still_open": False}]})
    with patch.object(llm.client.chat.completions, "create", return_value=reply) as create:
        result = llm.extract_meeting_intelligence("the whole transcript", reference_date=date(2026, 12, 29))
    assert result["gaps"] == [{"description": "The licence ends before the launch", "risk_level": "high"}]
    sent = create.call_args.kwargs["messages"][1]["content"]
    assert "the whole transcript" in sent and "Tuesday, 2026-12-29" in sent


def test_risks_from_the_parts_are_kept_if_the_separate_read_fails(monkeypatch):
    def fail(text, reference_date):
        raise RuntimeError("OpenAI is down")

    monkeypatch.setattr(llm, "_extract_part", lambda text, reference_date: _result(gaps=["Seen in one part"]))
    monkeypatch.setattr(llm, "_find_risks", fail)
    assert [g["description"] for g in llm.extract_meeting_intelligence("x")["gaps"]] == ["Seen in one part"]
