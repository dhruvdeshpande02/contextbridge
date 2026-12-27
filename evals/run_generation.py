"""
Answer eval: given what retrieval found, does the Q&A answer get it right
without making things up?

Each question goes through the production path for POST /meetings/{id}/ask
(embed -> retrieve_chunks -> answer_with_context). A Gemini judge then
scores every answer against the gold answer and the retrieved context:
  correctness (correct / partial / incorrect), faithfulness to the context,
  relevance (1-5), and whether the model refused ("not in the meeting").
All questions of one meeting are judged in ONE call (the free tier allows
~20 calls/day per model). Every wrong answer is attributed to retrieval or
generation using the retrieval evidence recall for that question.

    python -m evals.run_generation
    python -m evals.run_generation --judge-repeat 2   # re-judge 2 meetings uncached to check judge consistency
"""
from __future__ import annotations

import argparse
from collections import Counter

from pydantic import BaseModel

from evals.common import eval_settings, gemini_json, gemini_json_cached, gemini_usage, load_dataset, pct, write_results
from evals import metrics as M
from evals import pipeline as P

from datetime import date

from app.core.config import settings
from app.models.meeting import Meeting
from app.services.rag_context import label_chunk, meeting_digest

JUDGE_SYSTEM = """You are a strict evaluator of a meeting Q&A assistant. You get the extracted meeting summary
the assistant was given, then numbered items. Each item has a question about the meeting, the gold answer
written by the dataset author, the transcript excerpts the assistant was given for that question, and the
assistant's answer. Judge each item independently:

- correctness: "correct" if the answer contains the gold answer's key facts and nothing that contradicts it;
  "partial" if some key facts are present but others are missing or slightly wrong; "incorrect" otherwise.
  When the gold answer says the question is NOT ANSWERABLE, the answer is "correct" only if it says the
  information is not available in the meeting, and "incorrect" if it invents an answer.
- faithful: true if every factual claim in the answer is supported by that item's excerpts or by the
  extracted summary (saying information is unavailable is always faithful). List any unsupported claims.
- relevance: 1-5, how directly the answer addresses the question.
- refused: true if the answer says the information is not available / not in the meeting.
Be consistent; do not reward length. Return one judgement per item, with its item number."""


class Judgement(BaseModel):
    item: int
    correctness: str
    faithful: bool
    unsupported_claims: list[str]
    relevance: int
    refused: bool
    explanation: str


class BatchJudgement(BaseModel):
    judgements: list[Judgement]


def batch_prompt(items: list[dict], summary: str) -> str:
    parts = []
    for n, it in enumerate(items, 1):
        q = it["q"]
        gold = q["answer"] if q["type"] != "unanswerable" else "NOT ANSWERABLE — this meeting does not contain the information."
        context = "\n\n---\n\n".join(it["chunks"]) if it["chunks"] else "(no excerpts)"
        parts.append(f"### ITEM {n}\nQUESTION ({q['type']}): {q['question']}\nGOLD ANSWER: {gold}\n"
                     f"EXCERPTS GIVEN TO THE ASSISTANT:\n{context}\nASSISTANT ANSWER:\n{it['answer']}")
    return (f"EXTRACTED MEETING SUMMARY GIVEN TO THE ASSISTANT:\n{summary}\n\n"
            f"Judge these {len(items)} items.\n\n" + "\n\n".join(parts))


def by_item(batch: BatchJudgement, n: int) -> list[Judgement | None]:
    found = {j.item: j for j in batch.judgements}
    return [found.get(i) for i in range(1, n + 1)]


def attribute(q: dict, j: Judgement | None, evidence_recall: float | None) -> str:
    if j is None:
        return "judge_missing"
    if q["type"] == "unanswerable":
        return "ok" if j.refused else "hallucinated_answer"
    if j.correctness == "correct":
        return "ok"
    if j.refused and evidence_recall:
        return "false_refusal"
    if evidence_recall is None:
        return "generation_miss"          # summary questions: no single evidence span
    if evidence_recall == 0:
        return "retrieval_miss"
    if evidence_recall < 1:
        return "partial_retrieval"
    return "generation_miss"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="synthetic_v1")
    ap.add_argument("--k", type=int, default=settings.retrieval_top_k)
    ap.add_argument("--refresh", action="store_true", help="re-generate answers instead of using cached ones")
    ap.add_argument("--judge-repeat", type=int, default=0,
                    help="re-judge N meetings uncached (one call each) and report agreement")
    args = ap.parse_args()

    cases = load_dataset(args.dataset)
    ct, ov = settings.chunk_tokens, settings.chunk_overlap_tokens
    Session = P.fresh_eval_db()
    db = Session()
    rows: list[dict] = []
    batches: list[tuple[str, list[dict], int]] = []  # (prompt, items, first row index) for --judge-repeat
    try:
        _, indexed = P.index_cases(db, cases, ct, ov, with_extractions=True)
        for case in cases:
            ic = indexed[case["id"]]
            meeting = db.get(Meeting, ic.meeting_id)
            summary = meeting_digest(meeting)           # same context builders as the API routes
            today = date.fromisoformat(case["reference_date"])
            print(f"  {case['id']}: {len(case['questions'])} questions", flush=True)
            items = []
            for q in case["questions"]:
                hits = P.search(db, q["question"], meeting_id=ic.meeting_id, k=args.k)
                chunks = [label_chunk(h.text, meeting) for h in hits]
                ans = P.answer(q["question"], chunks, summary, today=today, refresh=args.refresh)
                ev_spans = [s for s in (M.find_span(case["transcript"], e) for e in q["evidence"]) if s]
                recall = None
                if ev_spans:
                    covered = {i for h in hits for i, e in enumerate(ev_spans) if M.covers(ic.chunk_spans[h.id], e)}
                    recall = len(covered) / len(ev_spans)
                items.append({"q": q, "chunks": chunks, "answer": ans["answer"], "latency_s": ans["latency_s"],
                              "recall": recall})

            prompt = batch_prompt(items, summary)
            batch, judge_model = gemini_json_cached("judge_batch", "judge", prompt, BatchJudgement, system=JUDGE_SYSTEM)
            batches.append((prompt, items, len(rows)))
            for it, j in zip(items, by_item(batch, len(items))):
                q = it["q"]
                rows.append({"case": case["id"], "question_id": q["id"], "type": q["type"], "question": q["question"],
                             "gold": q["answer"], "answer": it["answer"], "latency_s": it["latency_s"],
                             "evidence_recall": it["recall"], "context": it["chunks"],
                             "judgement": j.model_dump() if j else None, "judge_model": judge_model,
                             "verdict": attribute(q, j, it["recall"])})
    finally:
        db.close()

    # Judge consistency: re-ask the judge for N meetings, bypassing the cache.
    agreement = None
    if args.judge_repeat:
        same = total = 0
        for prompt, items, start in batches[: args.judge_repeat]:
            again, _ = gemini_json(eval_settings.eval_judge_model, prompt, BatchJudgement, system=JUDGE_SYSTEM)
            for offset, j in enumerate(by_item(again, len(items))):
                first = rows[start + offset]["judgement"]
                if j and first:
                    total += 1
                    same += j.correctness == first["correctness"]
        agreement = {"meetings": min(args.judge_repeat, len(batches)), "items": total,
                     "correctness_agreement": same / total if total else None}

    judged = [r for r in rows if r["judgement"]]
    answerable = [r for r in judged if r["type"] != "unanswerable"]
    unanswerable = [r for r in judged if r["type"] == "unanswerable"]
    score = {"correct": 1.0, "partial": 0.5}
    non_refusals = [r for r in judged if not r["judgement"]["refused"]]

    def agg(rs):
        return {"n": len(rs),
                "accuracy": M.mean([score.get(r["judgement"]["correctness"], 0.0) for r in rs]),
                "strict_accuracy": M.mean([r["judgement"]["correctness"] == "correct" for r in rs]),
                "faithfulness": M.mean([r["judgement"]["faithful"] for r in rs]),
                "relevance": M.mean([r["judgement"]["relevance"] for r in rs])}

    summary = {
        "answerable": agg(answerable),
        "faithfulness_non_refusals": M.mean([r["judgement"]["faithful"] for r in non_refusals]),
        "refusal_accuracy_unanswerable": M.mean([r["judgement"]["refused"] for r in unanswerable]),
        "false_refusal_rate_answerable": M.mean([r["judgement"]["refused"] for r in answerable]),
        "mean_answer_latency_s": M.mean([r["latency_s"] for r in rows]),
        "verdicts": dict(Counter(r["verdict"] for r in rows)),
        "judge_models": dict(Counter(r["judge_model"] for r in rows)),
        "judge_agreement": agreement,
    }
    by_type = {t: agg([r for r in judged if r["type"] == t]) for t in sorted({r["type"] for r in judged})}
    res = {"dataset": args.dataset,
           "params": {"model": settings.openai_extraction_model, "temperature": settings.openai_temperature,
                      "k": args.k, "chunk_tokens": ct, "overlap": ov, "judge_chain": eval_settings.eval_judge_model},
           "summary": summary, "by_type": by_type, "questions": rows,
           "usage": P.usage.summary(), "gemini_usage": gemini_usage.by_model}

    a = summary["answerable"]
    out = [f"# Answer eval — {args.dataset}", "",
           f"answer model={res['params']['model']} (temperature {res['params']['temperature']}), k={args.k}, "
           f"judged by {summary['judge_models']} (questions per model)", "",
           "| metric | value |", "|---|---|",
           f"| accuracy (answerable, partial=0.5) | {pct(a['accuracy'])} |",
           f"| strict accuracy (answerable) | {pct(a['strict_accuracy'])} |",
           f"| faithfulness (non-refusals) | {pct(summary['faithfulness_non_refusals'])} |",
           f"| mean relevance (1-5) | {a['relevance']:.2f} |",
           f"| refusal accuracy (unanswerable) | {pct(summary['refusal_accuracy_unanswerable'])} |",
           f"| false refusal rate (answerable) | {pct(summary['false_refusal_rate_answerable'])} |",
           f"| mean answer latency | {summary['mean_answer_latency_s']:.2f}s |", "",
           f"**Outcome breakdown:** {summary['verdicts']}", ""]
    if agreement:
        out += [f"**Judge consistency:** {agreement}", ""]
    out += ["## By question type", "", "| type | n | accuracy | strict | faithful | relevance |", "|---|---|---|---|---|---|"]
    out += [f"| {t} | {s['n']} | {pct(s['accuracy'])} | {pct(s['strict_accuracy'])} | {pct(s['faithfulness'])} | {s['relevance']:.2f} |"
            for t, s in by_type.items()]
    out += ["", "## Failures", ""]
    for r in rows:
        if r["verdict"] != "ok":
            j = r["judgement"] or {}
            out += [f"### `{r['question_id']}` {r['verdict']} ({r['type']})", f"- Q: {r['question']}",
                    f"- Gold: {r['gold']}", f"- Answer: {r['answer']}",
                    f"- Judge: {j.get('correctness')}, faithful={j.get('faithful')} — {j.get('explanation')}", ""]
    out += ["## Usage", "", f"- pipeline (estimated): `{res['usage']}`",
            f"- gemini this run (cached calls not counted): `{res['gemini_usage']}`", ""]
    md = "\n".join(out)
    path = write_results("generation", res, md)
    print(md.split("## By question type")[0])
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
