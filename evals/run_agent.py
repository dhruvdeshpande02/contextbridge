"""
Same questions, two ways of answering: the original Q&A route vs the agent.

    python -m evals.run_agent before           # score the original route
    python -m evals.run_agent agent            # score the agent
    python -m evals.run_agent agent --set trail  # another question set
    python -m evals.run_agent compare A B      # two result .json files, side by side

An answer passes if it contains every `need` pattern and no `avoid` pattern
(see agent_cases.py). Every question is asked several times, because the model
does not answer identically each time.
"""
from __future__ import annotations

import argparse
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from evals.common import eval_settings, pct, write_results
from evals.agent_cases import FRESH_MEETINGS, FRESH_QUESTIONS, MEETINGS, QUESTIONS, TODAY, TRAIL_MEETINGS, TRAIL_QUESTIONS, Q
from evals.agent_cases import FINAL_MEETINGS, FINAL_QUESTIONS, OVERVIEW_QUESTIONS
from evals.agent_cases import HANDOVER_MEETINGS, HANDOVER_QUESTIONS, LARGE_MEETINGS, LARGE_QUESTIONS, LIVE_MEETINGS, LIVE_QUESTIONS
from evals.agent_cases import UNSEEN_LARGE_MEETINGS, UNSEEN_MEETINGS, UNSEEN_QUESTIONS
from evals.pipeline import embed, fresh_eval_db

from app.core.config import settings
from app.models.action_item import ActionItem
from app.models.decision import Decision
from app.models.gap import Gap
from app.models.meeting import Meeting, MeetingStatus
from app.models.meeting_chunk import MeetingChunk
from app.models.user import User
from app.services import llm
from app.services.chunking import chunk_text
from app.services.rag_context import label_chunk, meetings_overview
from app.services.retrieval import retrieve_chunks


# ── Real token counts, per question ──────────────────────────────────────────

_local = threading.local()
_create = llm.client.chat.completions.create


def _metered(*args, **kwargs):
    response = _create(*args, **kwargs)
    _local.calls += 1
    _local.tokens_in += response.usage.prompt_tokens
    _local.tokens_out += response.usage.completion_tokens
    return response


llm.client.chat.completions.create = _metered


SETS = {"main": (MEETINGS, QUESTIONS), "fresh": (FRESH_MEETINGS, FRESH_QUESTIONS),
        "trail": (TRAIL_MEETINGS, TRAIL_QUESTIONS),
        "final": (FINAL_MEETINGS, FINAL_QUESTIONS),
        "overview": (MEETINGS, OVERVIEW_QUESTIONS),
        "live": (LIVE_MEETINGS, LIVE_QUESTIONS),
        "handover": (HANDOVER_MEETINGS, HANDOVER_QUESTIONS),
        "large": (LARGE_MEETINGS, LARGE_QUESTIONS),
        "unseen": (UNSEEN_MEETINGS, UNSEEN_QUESTIONS),
        "unseen-large": (UNSEEN_LARGE_MEETINGS, UNSEEN_QUESTIONS)}


# ── Data ─────────────────────────────────────────────────────────────────────

def seed(db, meetings):
    user = User(email="agent-eval@contextbridge.local", hashed_password="!")
    db.add(user)
    db.flush()
    start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    for i, m in enumerate(meetings):
        text = "\n".join(m.said)
        meeting = Meeting(user_id=user.id, title=m.title, raw_transcript=text, status=MeetingStatus.completed,
                          meeting_date=date.fromisoformat(m.day), created_at=start + timedelta(days=i))
        meeting.decisions = [Decision(text=t, owner=o, confidence=1.0) for t, o in m.decisions]
        meeting.action_items = [ActionItem(text=a[0], assignee=a[1], due_date=a[2] and date.fromisoformat(a[2]),
                                           depends_on=a[3] if len(a) > 3 else None) for a in m.actions]
        meeting.gaps = [Gap(description=t, risk_level=r) for t, r in m.gaps]
        pieces = chunk_text(text)
        meeting.chunks = [MeetingChunk(chunk_index=n, text=p, embedding=v) for n, (p, v) in enumerate(zip(pieces, embed(pieces)))]
        db.add(meeting)
    db.commit()
    return user


# ── The two ways of answering ────────────────────────────────────────────────

def answer_before(db, user, question: str, history: list[dict]) -> tuple[str, list]:
    """What POST /meetings/query did before the agent: one search, one prompt."""
    meetings = db.query(Meeting).filter(Meeting.user_id == user.id).order_by(Meeting.created_at.desc()).all()
    standalone = llm.condense_question(question, history)
    chunks = retrieve_chunks(db, llm.embed_texts([standalone])[0], user_id=user.id)
    return llm.answer_with_context(question, [label_chunk(c.text, c.meeting) for c in chunks],
                                   metadata=meetings_overview(meetings), history=history, today=TODAY,
                                   interpreted=standalone), []


def answer_agent(db, user, question: str, history: list[dict]) -> tuple[str, list]:
    from app.services.agent import run_agent

    result = run_agent(db, user.id, question, history, today=TODAY)
    return result.answer, [f"{s.tool}({s.arguments})" for s in result.steps]


def grade(q: Q, answer: str) -> list[str]:
    """Reasons it failed; empty means it passed."""
    return ([f"missing /{p}/" for p in q.need if not re.search(p, answer, re.I)]
            + [f"should not mention /{p}/" for p in q.avoid if re.search(p, answer, re.I)])


# ── Runs and reports ─────────────────────────────────────────────────────────

def run(mode: str, repeats: int, question_set: str) -> Path:
    meetings, questions = SETS[question_set]
    answer_fn = {"before": answer_before, "agent": answer_agent}[mode]
    settings.openai_temperature = None   # as in production, so scores include its run-to-run variation
    sessions = fresh_eval_db()
    with sessions() as db:
        user_id = seed(db, meetings).id

    def ask(job):
        q, n = job
        _local.calls = _local.tokens_in = _local.tokens_out = 0
        started = time.perf_counter()
        with sessions() as db:
            user, history = db.get(User, user_id), []
            if q.after:
                earlier, _ = answer_fn(db, user, q.after, [])
                history = [{"role": "user", "content": q.after}, {"role": "assistant", "content": earlier}]
            answer, steps = answer_fn(db, user, q.ask, history)
        return {"id": q.id, "kind": q.kind, "question": q.ask, "try": n, "answer": answer, "steps": steps,
                "problems": grade(q, answer or ""), "seconds": round(time.perf_counter() - started, 1),
                "calls": _local.calls, "tokens_in": _local.tokens_in, "tokens_out": _local.tokens_out}

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(ask, [(q, n) for q in questions for n in range(1, repeats + 1)]))

    s = summarise(rows)
    lines = [f"# {mode}, {question_set} questions: {pct(s['passed'])} of answers correct", "",
             f"{len(questions)} questions, {repeats} tries each. "
             f"Average {s['seconds']:.1f}s, {s['calls']:.1f} model calls and ${s['cost_per_1000']:.2f} per 1,000 questions.", "",
             "| Question | Kind | Passed | Problem |", "|---|---|---|---|"]
    for q in questions:
        mine = [r for r in rows if r["id"] == q.id]
        why = sorted({p for r in mine for p in r["problems"]})
        lines.append(f"| {q.ask} | {q.kind} | {sum(not r['problems'] for r in mine)}/{len(mine)} | {'; '.join(why).replace('|', '¦')} |")
    path = write_results(f"agent-{question_set}-{mode}", {"mode": mode, "set": question_set, "summary": s, "rows": rows}, "\n".join(lines) + "\n")
    print("\n".join(lines), f"\n\nSaved {path}")
    return path


def summarise(rows: list[dict]) -> dict:
    def avg(key):
        return sum(r[key] for r in rows) / len(rows)

    kinds = dict.fromkeys(r["kind"] for r in rows)
    return {
        "passed": sum(not r["problems"] for r in rows) / len(rows),
        "by_kind": {k: sum(not r["problems"] for r in rows if r["kind"] == k) / sum(r["kind"] == k for r in rows) for k in kinds},
        "seconds": avg("seconds"), "calls": avg("calls"), "tokens_in": avg("tokens_in"), "tokens_out": avg("tokens_out"),
        "cost_per_1000": (avg("tokens_in") * eval_settings.price_chat_input + avg("tokens_out") * eval_settings.price_chat_output) / 1000,
    }


def compare(a: str, b: str) -> None:
    one, two = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a, b))
    x, y = one["summary"], two["summary"]
    print(f"| | {one['mode']} | {two['mode']} |\n|---|---|---|")
    print(f"| **All answers correct** | {pct(x['passed'])} | {pct(y['passed'])} |")
    for k in x["by_kind"]:
        print(f"| {k} | {pct(x['by_kind'][k])} | {pct(y['by_kind'].get(k, 0))} |")
    for label, key, f in [("Seconds", "seconds", ".1f"), ("Model calls", "calls", ".1f"),
                          ("Input tokens", "tokens_in", ",.0f"), ("Cost per 1,000 questions, $", "cost_per_1000", ".2f")]:
        print(f"| {label} | {x[key]:{f}} | {y[key]:{f}} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["before", "agent", "compare"])
    parser.add_argument("files", nargs="*")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--set", choices=list(SETS), default="main")
    args = parser.parse_args()
    compare(*args.files) if args.mode == "compare" else run(args.mode, args.repeats, args.set)
