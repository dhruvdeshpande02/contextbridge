"""
Retrieval eval: does vector search put the evidence in front of the model?

For every answerable question, a chunk is relevant if it contains at least
half of one of the question's gold evidence quotes. Two modes:
  scoped  - search one meeting, like POST /meetings/{id}/ask
  global  - search every meeting of the user, like POST /meetings/query
            (the other transcripts act as distractors)

    python -m evals.run_retrieval
    python -m evals.run_retrieval --chunk-tokens 500 --overlap 100 --k 8
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from evals.common import load_dataset, pct, write_results
from evals import metrics as M
from evals import pipeline as P

from app.core.config import settings


def evaluate(cases: list[dict], *, chunk_tokens: int, overlap: int, k: int, modes: list[str]) -> dict:
    Session = P.fresh_eval_db()
    db = Session()
    try:
        user_id, indexed = P.index_cases(db, cases, chunk_tokens, overlap)
        n_chunks = sum(len(ic.chunk_spans) for ic in indexed.values())
        rows = []
        for case in cases:
            ic = indexed[case["id"]]
            for q in case["questions"]:
                if q["type"] in ("unanswerable", "summary") or not q["evidence"]:
                    continue
                ev_spans = [s for s in (M.find_span(case["transcript"], e) for e in q["evidence"]) if s]
                # How many chunks in this meeting contain evidence at all (ideal ranking for nDCG).
                n_relevant = sum(1 for span in ic.chunk_spans.values() if any(M.covers(span, e) for e in ev_spans))
                for mode in modes:
                    scope = {"meeting_id": ic.meeting_id} if mode == "scoped" else {"user_id": user_id}
                    hits = P.search(db, q["question"], k=k, **scope)
                    rels, covered = [], set()
                    for h in hits:
                        span = ic.chunk_spans.get(h.id)  # None = chunk from another meeting
                        hit_ev = {i for i, e in enumerate(ev_spans) if span and M.covers(span, e)}
                        covered |= hit_ev
                        rels.append(bool(hit_ev))
                    rows.append({
                        "case": case["id"], "question_id": q["id"], "type": q["type"], "mode": mode,
                        "question": q["question"],
                        "hit": M.hit_at_k(rels, k), "precision": M.precision_at_k(rels, k),
                        "rr": M.reciprocal_rank(rels), "ndcg": M.ndcg_at_k(rels, k, n_relevant),
                        "evidence_recall": M.recall_fraction(len(covered), len(ev_spans)),
                        "relevance": rels,
                        "foreign_chunks": sum(1 for h in hits if h.id not in ic.chunk_spans),
                    })
    finally:
        db.close()

    def agg(rs: list[dict]) -> dict:
        return {
            "n": len(rs),
            f"hit@{k}": M.mean([r["hit"] for r in rs]),
            f"recall@{k}": M.mean([r["evidence_recall"] for r in rs]),
            f"precision@{k}": M.mean([r["precision"] for r in rs]),
            "mrr": M.mean([r["rr"] for r in rs]),
            f"ndcg@{k}": M.mean([r["ndcg"] for r in rs]),
        }

    by_mode = {mode: agg([r for r in rows if r["mode"] == mode]) for mode in modes}
    by_type = defaultdict(dict)
    for mode in modes:
        for t in sorted({r["type"] for r in rows}):
            by_type[mode][t] = agg([r for r in rows if r["mode"] == mode and r["type"] == t])
    return {
        "params": {"chunk_tokens": chunk_tokens, "overlap": overlap, "k": k,
                   "embedding_model": settings.openai_embedding_model, "chunks_indexed": n_chunks},
        "summary": by_mode, "by_type": dict(by_type), "questions": rows,
    }


def to_markdown(res: dict, dataset: str) -> str:
    p, k = res["params"], res["params"]["k"]
    cols = [f"hit@{k}", f"recall@{k}", f"precision@{k}", "mrr", f"ndcg@{k}"]
    out = [f"# Retrieval eval — {dataset}", "",
           f"chunk_tokens={p['chunk_tokens']}, overlap={p['overlap']}, k={k}, "
           f"embeddings={p['embedding_model']}, {p['chunks_indexed']} chunks indexed", "",
           "| mode | n | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    for mode, s in res["summary"].items():
        out.append(f"| {mode} | {s['n']} | " + " | ".join(pct(s[c]) if c != "mrr" else f"{s[c]:.3f}" for c in cols) + " |")
    for mode, types in res["by_type"].items():
        out += ["", f"## By question type ({mode})", "", "| type | n | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
        for t, s in types.items():
            out.append(f"| {t} | {s['n']} | " + " | ".join(pct(s[c]) if c != "mrr" else f"{s[c]:.3f}" for c in cols) + " |")
    misses = [r for r in res["questions"] if r["mode"] == "scoped" and r["evidence_recall"] < 1]
    out += ["", f"## Scoped questions with evidence missing from the top {k} ({len(misses)})", ""]
    out += [f"- `{r['question_id']}` ({r['type']}) recall {pct(r['evidence_recall'])}: {r['question']}" for r in misses] or ["- none"]
    out += ["", "## Pipeline usage (estimated)", "", f"`{res['usage']}`", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="synthetic_v1")
    ap.add_argument("--chunk-tokens", type=int, default=settings.chunk_tokens)
    ap.add_argument("--overlap", type=int, default=settings.chunk_overlap_tokens)
    ap.add_argument("--k", type=int, default=settings.retrieval_top_k)
    ap.add_argument("--modes", nargs="+", default=["scoped", "global"], choices=["scoped", "global"])
    args = ap.parse_args()

    cases = load_dataset(args.dataset)
    res = evaluate(cases, chunk_tokens=args.chunk_tokens, overlap=args.overlap, k=args.k, modes=args.modes)
    res["usage"] = P.usage.summary()
    res["dataset"] = args.dataset
    md = to_markdown(res, args.dataset)
    path = write_results("retrieval", res, md)
    print(md.split("## By question type")[0])
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
