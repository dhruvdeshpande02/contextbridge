"""Tests for the agent loop, with a scripted model. No real OpenAI calls."""
import json
import uuid
from datetime import date
from types import SimpleNamespace as NS

import pytest

from app.services import agent

USER, DB, TODAY = uuid.uuid4(), object(), date(2026, 12, 27)


def text(content):
    return NS(content=content, tool_calls=None)


def tools(*calls):
    return NS(content=None, tool_calls=[NS(id=f"call_{i}", function=NS(name=n, arguments=json.dumps(a)))
                                        for i, (n, a) in enumerate(calls)])


@pytest.fixture()
def model(monkeypatch):
    """Replies in order; the last one repeats. Records what it was sent."""
    m = NS(replies=[], sent=[], ran=[])

    def create(**kwargs):
        m.sent.append({**kwargs, "messages": list(kwargs["messages"])})
        reply = m.replies.pop(0) if len(m.replies) > 1 else m.replies[0]
        return NS(choices=[NS(message=reply)])

    def run_tool(db, user_id, name, arguments, today=None):
        m.ran.append((db, user_id, name, json.loads(arguments), today))
        return {"found": name}

    monkeypatch.setattr(agent.client.chat.completions, "create", create)
    monkeypatch.setattr(agent, "run_tool", run_tool)
    return m


def ask(**kwargs):
    return agent.run_agent(DB, USER, "What does Arjun owe?", today=TODAY, **kwargs)


def test_text_reply_is_the_answer_and_stops(model):
    model.replies = [text("Nothing.")]
    result = ask()
    assert (result.answer, result.steps, len(model.sent)) == ("Nothing.", [], 1)


def test_tool_result_goes_back_to_the_model_which_can_look_again(model):
    model.replies = [tools(("list_action_items", {"assignee": "Arjun"})),
                     tools(("search_transcripts", {"query": "security review"})), text("Done.")]
    result = ask()
    assert result.answer == "Done."
    assert [s.tool for s in result.steps] == ["list_action_items", "search_transcripts"]
    request, response = model.sent[1]["messages"][-2:]
    assert request["tool_calls"][0]["id"] == response["tool_call_id"] == "call_0"
    assert json.loads(response["content"]) == {"found": "list_action_items"}


def test_tools_run_as_the_logged_in_user_even_if_the_model_names_another(model):
    model.replies = [tools(("list_action_items", {"user_id": str(uuid.uuid4())})), text("ok")]
    ask()
    assert model.ran[0][:2] == (DB, USER) and model.ran[0][4] == TODAY


def test_every_call_in_one_reply_gets_its_own_result(model):
    model.replies = [tools(("get_meeting", {}), ("list_action_items", {})), text("ok")]
    ask()
    assert [m["tool_call_id"] for m in model.sent[1]["messages"] if m["role"] == "tool"] == ["call_0", "call_1"]


def test_stops_after_the_round_limit_with_tools_off_in_the_last_round(model):
    model.replies = [tools(("list_action_items", {}))]
    result = ask()
    assert len(model.sent) == agent.MAX_ROUNDS
    assert [s["tool_choice"] for s in model.sent] == ["required"] + ["auto"] * (agent.MAX_ROUNDS - 2) + ["none"]
    assert result.answer


def test_one_reply_cannot_exceed_the_tool_limit(model):
    model.replies = [tools(*[("search_transcripts", {"query": str(i)}) for i in range(30)]), text("ok")]
    result = ask()
    assert len(model.ran) == len(result.steps) == agent.MAX_TOOL_CALLS
    results = [m for m in model.sent[1]["messages"] if m["role"] == "tool"]
    assert len(results) == 30 and "limit" in results[-1]["content"]   # each request still gets a reply
    assert model.sent[1]["tool_choice"] == "none"


def test_an_exact_repeat_is_not_run_again(model):
    model.replies = [tools(("list_action_items", {})), tools(("list_action_items", {})), text("ok")]
    result = ask()
    assert len(model.ran) == len(result.steps) == 1
    assert "already made" in model.sent[2]["messages"][-1]["content"]


def test_earlier_conversation_is_included_before_the_question(model):
    model.replies = [text("ok")]
    ask(history=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}])
    assert [m["content"] for m in model.sent[0]["messages"][1:]] == ["Hi", "Hello", "What does Arjun owe?"]


def test_events_name_each_tool_before_the_answer(model):
    model.replies = [tools(("list_risks", {}), ("list_meetings", {})), text("Done.")]
    *names, result = agent.agent_events(DB, USER, "q", today=TODAY)
    assert names == ["list_risks", "list_meetings"] and result.answer == "Done."


def test_sources_are_the_meetings_the_answer_names():
    ref = lambda id_, title: {"meeting_id": id_, "meeting_title": title}   # noqa: E731
    step = agent.Step("list_action_items", "{}", {
        "action_items": [ref("1", "Launch sync"), ref("2", "Budget review"), ref("1", "Launch sync")],
        "blockers": [{"mentions": [ref("3", "Audit weekly")]}]})
    result = agent.AgentResult("Bob, from **launch sync**, waits on the Audit weekly item.", [step])
    assert result.sources == ["1", "3"]
