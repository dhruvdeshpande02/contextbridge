"""
Generate the synthetic eval dataset with Gemini.

For each spec in evals/specs.py, Gemini writes a meeting transcript together
with its gold labels (decisions, action items, gaps) and Q&A pairs whose
evidence is quoted from the transcript. Every case is validated
automatically (quotes must appear verbatim, dates must be ISO, question mix
must be right); a failing case is regenerated with the errors fed back.

    python -m evals.generate_dataset                 # all specs -> synthetic_v1
    python -m evals.generate_dataset --only s01 s02  # a subset
    python -m evals.generate_dataset --refresh       # ignore the cache

Writes evals/datasets/<name>.jsonl plus <name>_review.md for human spot-checks.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date
from typing import Optional

from pydantic import BaseModel

from evals.common import DATASETS_DIR, cache_key, cached, eval_settings, gemini_json, gemini_usage
from evals.metrics import find_span
from evals.specs import COMMON_QUESTIONS, SPECS

PROMPT_VERSION = 1
QUESTION_TYPES = {"lookup": 2, "owner": 1, "date": 1, "multi_hop": 1, "summary": 1, "unanswerable": 1}


class GDecision(BaseModel):
    text: str
    owner: Optional[str]
    evidence: str


class GAction(BaseModel):
    text: str
    assignee: Optional[str]
    due_date: Optional[str]
    depends_on: Optional[str]
    evidence: str


class GGap(BaseModel):
    description: str
    risk_level: str
    rationale: str


class GQuestion(BaseModel):
    question: str
    type: str
    answer: Optional[str]
    evidence: list[str]


class GMeeting(BaseModel):
    transcript: str
    meeting_date: str
    decisions: list[GDecision]
    action_items: list[GAction]
    gaps: list[GGap]
    questions: list[GQuestion]


SYSTEM = """You create evaluation data for a meeting-intelligence system that extracts decisions,
action items and implied gaps from transcripts and answers questions about them.

Write a realistic meeting transcript and its exact gold labels.

Transcript rules:
- One utterance per line, formatted "Name: what they said". No timestamps, no stage directions.
- Natural speech: some filler, interruptions, people changing their minds.
- Within the first few lines, someone states today's date naturally, including the weekday and month
  (e.g. "it's Tuesday, June 23rd"). The meeting takes place on the reference date given.

Gold label rules:
- decisions: only explicit, final decisions. Opinions, suggestions and reversed decisions are NOT decisions.
  owner = the person named as owning it, else null.
- action_items: concrete tasks someone is asked or volunteers to do. assignee = the person (or team name)
  if stated, else null. due_date = ISO YYYY-MM-DD if a deadline is stated, resolving relative phrases
  ("next Friday", "end of the month") against the meeting date; else null. depends_on = a short
  description of what blocks it, else null.
- gaps: risks or unresolved issues that the speakers did NOT explicitly flag as risks but that are implied
  (unowned deadline, unresolved disagreement, unacknowledged dependency). risk_level is low, medium or high.
- evidence (decisions, action items, questions): copy text CHARACTER-FOR-CHARACTER from a single transcript
  line, contiguous, 5-25 words, without the "Name:" prefix. Never paraphrase evidence.

Question rules:
- answer: a concise gold answer. For 'unanswerable' questions answer is null and evidence is [].
- evidence: every quote needed to answer (two or more for multi_hop, each from a different line).
  'summary' questions may have evidence [].
"""


def build_prompt(spec: dict, feedback: list[str] | None) -> str:
    lines = [
        f"Meeting title: {spec['title']}",
        f"Reference date (the day the meeting happens): {spec['reference_date']} "
        f"({date.fromisoformat(spec['reference_date']).strftime('%A')})",
        f"Scenario: {spec['scenario']}",
        f"Target length: about {spec['length_words']} words of transcript.",
        "Facts to plant (the gold labels must reflect exactly what the transcript says):",
        *[f"- {p}" for p in spec["plant"]],
        COMMON_QUESTIONS,
    ]
    if feedback:
        lines += ["", "Your previous attempt failed validation. Fix ALL of these problems:", *[f"- {f}" for f in feedback]]
    return "\n".join(lines)


def render_vtt(transcript: str) -> str:
    """Render 'Name: text' lines as a WebVTT file (cue ids + timestamps)."""
    out = ["WEBVTT", ""]
    t = 0
    for n, line in enumerate((l for l in transcript.splitlines() if l.strip()), start=1):
        start, end = t, t + 4
        out += [str(n), f"00:{start // 60:02d}:{start % 60:02d}.000 --> 00:{end // 60:02d}:{end % 60:02d}.000", line.strip(), ""]
        t = end + 1
    return "\n".join(out)


def _iso(s: str | None) -> bool:
    if s is None:
        return True
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def validate(spec: dict, m: GMeeting, transcript: str) -> list[str]:
    errs: list[str] = []
    if m.meeting_date != spec["reference_date"]:
        errs.append(f"meeting_date must be {spec['reference_date']}, got {m.meeting_date}")
    words = len(transcript.split())
    # Flash models top out around 1,500-2,000 words per response, so the
    # floor is loose; what matters is enough text for several chunks.
    if words < 0.45 * spec["length_words"]:
        errs.append(f"transcript too short: {words} words, target {spec['length_words']}")

    def check_quote(where: str, q: str) -> None:
        if find_span(transcript, q) is None:
            errs.append(f"{where}: evidence not found verbatim in transcript: {q!r}")

    for i, d in enumerate(m.decisions):
        check_quote(f"decision {i}", d.evidence)
    for i, a in enumerate(m.action_items):
        check_quote(f"action_item {i}", a.evidence)
        if not _iso(a.due_date):
            errs.append(f"action_item {i}: due_date not ISO YYYY-MM-DD: {a.due_date!r}")
        elif a.due_date and a.due_date < spec["reference_date"]:
            errs.append(f"action_item {i}: due_date {a.due_date} is before the meeting date")
    for i, g in enumerate(m.gaps):
        if g.risk_level not in {"low", "medium", "high"}:
            errs.append(f"gap {i}: risk_level must be low/medium/high, got {g.risk_level!r}")

    counts = Counter(q.type for q in m.questions)
    if dict(counts) != QUESTION_TYPES:
        errs.append(f"question types must be exactly {QUESTION_TYPES}, got {dict(counts)}")
    for i, q in enumerate(m.questions):
        if q.type == "unanswerable":
            if q.answer is not None or q.evidence:
                errs.append(f"question {i} is unanswerable: answer must be null and evidence []")
            continue
        if not q.answer:
            errs.append(f"question {i}: answer is empty")
        if q.type != "summary" and not q.evidence:
            errs.append(f"question {i} ({q.type}): needs at least one evidence quote")
        if q.type == "multi_hop" and len(q.evidence) < 2:
            errs.append(f"question {i} (multi_hop): needs at least two evidence quotes")
        for ev in q.evidence:
            check_quote(f"question {i}", ev)
    return errs


def generate_case(spec: dict, *, model: str, max_attempts: int = 3) -> dict:
    from app.services.transcript_parser import parse_transcript

    feedback = None
    for attempt in range(1, max_attempts + 1):
        print(f"  {spec['id']}: generating (attempt {attempt})", flush=True)
        m, used = gemini_json(model, build_prompt(spec, feedback), GMeeting, system=SYSTEM)
        raw = m.transcript.strip()
        if spec["format"] == "vtt":
            # Round-trip through the production parser, as an uploaded .vtt would.
            transcript = parse_transcript("meeting.vtt", render_vtt(raw).encode("utf-8"))
        else:
            transcript = parse_transcript("meeting.txt", raw.encode("utf-8"))
        errs = validate(spec, m, transcript)
        if not errs:
            return {
                "id": spec["id"], "title": spec["title"], "format": spec["format"],
                "reference_date": spec["reference_date"], "transcript": transcript,
                "gold": {
                    "meeting_date": m.meeting_date,
                    "decisions": [d.model_dump() for d in m.decisions],
                    "action_items": [a.model_dump() for a in m.action_items],
                    "gaps": [g.model_dump() for g in m.gaps],
                },
                "questions": [{"id": f"{spec['id']}-q{i + 1}", **q.model_dump()} for i, q in enumerate(m.questions)],
                "generator": {"model": used, "prompt_version": PROMPT_VERSION, "attempts": attempt},
            }
        print(f"    {len(errs)} validation error(s): {errs[:3]}", flush=True)
        feedback = errs
    raise RuntimeError(f"{spec['id']}: still invalid after {max_attempts} attempts: {feedback}")


def review_markdown(cases: list[dict]) -> str:
    out = ["# Synthetic dataset — review sheet", "",
           "Spot-check each case: are the gold labels what a careful human would extract? "
           "Are relative due dates resolved correctly? Is each 'unanswerable' question really unanswered?", ""]
    for c in cases:
        g = c["gold"]
        out += [f"## {c['id']} — {c['title']} ({c['format']}, {len(c['transcript'].split())} words, meeting {g['meeting_date']})", ""]
        out += ["**Decisions**"] + [f"- {d['text']} — owner: {d['owner']}  \n  > {d['evidence']}" for d in g["decisions"]] + [""]
        out += ["**Action items**"] + [
            f"- {a['text']} — assignee: {a['assignee']}, due: {a['due_date']}, depends on: {a['depends_on']}  \n  > {a['evidence']}"
            for a in g["action_items"]] + [""]
        out += ["**Gaps**"] + [f"- [{x['risk_level']}] {x['description']} — _{x['rationale']}_" for x in g["gaps"]] + [""]
        out += ["**Questions**"] + [
            f"- `{q['type']}` {q['question']}  \n  answer: {q['answer']}" + "".join(f"  \n  > {e}" for e in q["evidence"])
            for q in c["questions"]] + ["", "---", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="synthetic_v1")
    ap.add_argument("--only", nargs="*", help="spec ids to (re)generate")
    ap.add_argument("--refresh", action="store_true", help="ignore cached generations")
    args = ap.parse_args()

    model = eval_settings.eval_generator_model
    path = DATASETS_DIR / f"{args.name}.jsonl"
    existing: dict[str, dict] = {}
    if path.exists():
        existing = {c["id"]: c for c in (json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip())}

    def save() -> None:
        DATASETS_DIR.mkdir(parents=True, exist_ok=True)
        ordered = [existing[k] for k in sorted(existing)]
        path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in ordered), encoding="utf-8")
        (DATASETS_DIR / f"{args.name}_review.md").write_text(review_markdown(ordered), encoding="utf-8")

    specs = [s for s in SPECS if not args.only or s["id"] in args.only]
    todo = [s for s in specs if args.refresh or s["id"] not in existing]
    print(f"{len(specs) - len(todo)} case(s) already in {path.name}; generating {len(todo)} with chain {model}")
    try:
        for spec in todo:
            key = cache_key("case", PROMPT_VERSION, SYSTEM, spec)
            existing[spec["id"]] = cached("dataset", key, lambda s=spec: generate_case(s, model=model),
                                          refresh=args.refresh)
            save()  # keep progress if a later case runs out of quota
    finally:
        save()
    cases = [existing[k] for k in sorted(existing)]

    nq = sum(len(c["questions"]) for c in cases)
    print(f"Wrote {path} — {len(cases)} transcripts, {nq} questions")
    print(f"Gemini usage: {gemini_usage.by_model}")


if __name__ == "__main__":
    main()
