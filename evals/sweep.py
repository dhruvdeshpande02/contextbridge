"""
Retrieval parameter sweep: try chunk size / overlap / k combinations and
compare recall against how much context each setting sends to the model.
Embeddings are cached per chunk text, so only new chunk shapes cost money.

    python -m evals.sweep
    python -m evals.sweep --chunk-tokens 200 300 500 --overlap 0 50 --k 3 5 8
"""
from __future__ import annotations

import argparse
import itertools

from evals.common import load_dataset, pct, write_results
from evals import pipeline as P
from evals.run_retrieval import evaluate


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="synthetic_v1")
    ap.add_argument("--chunk-tokens", type=int, nargs="+", default=[200, 300, 500])
    ap.add_argument("--overlap", type=int, nargs="+", default=[0, 50, 100])
    ap.add_argument("--k", type=int, nargs="+", default=[3, 5, 8])
    ap.add_argument("--mode", default="scoped", choices=["scoped", "global"])
    args = ap.parse_args()

    cases = load_dataset(args.dataset)
    rows = []
    for ct, ov in itertools.product(args.chunk_tokens, args.overlap):
        if ov >= ct:
            continue
        for k in args.k:
            print(f"  chunk_tokens={ct} overlap={ov} k={k}", flush=True)
            res = evaluate(cases, chunk_tokens=ct, overlap=ov, k=k, modes=[args.mode])
            s = res["summary"][args.mode]
            rows.append({"chunk_tokens": ct, "overlap": ov, "k": k, "context_tokens": ct * k,
                         "hit": s[f"hit@{k}"], "recall": s[f"recall@{k}"], "precision": s[f"precision@{k}"],
                         "mrr": s["mrr"], "ndcg": s[f"ndcg@{k}"]})

    rows.sort(key=lambda r: (-r["recall"], r["context_tokens"]))
    out = [f"# Retrieval sweep — {args.dataset} ({args.mode})", "",
           "Sorted by evidence recall, then by context size (tokens sent to the model ≈ chunk_tokens × k).", "",
           "| chunk | overlap | k | ctx tokens | hit | recall | precision | MRR | nDCG |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        marker = " ← current" if (r["chunk_tokens"], r["overlap"], r["k"]) == (300, 50, 5) else ""
        out.append(f"| {r['chunk_tokens']} | {r['overlap']} | {r['k']} | {r['context_tokens']} | {pct(r['hit'])} | "
                   f"{pct(r['recall'])} | {pct(r['precision'])} | {r['mrr']:.3f} | {pct(r['ndcg'])}{marker} |")
    out += ["", f"Pipeline usage (estimated): `{P.usage.summary()}`", ""]
    md = "\n".join(out)
    path = write_results("sweep", {"dataset": args.dataset, "mode": args.mode, "rows": rows}, md)
    print(md)
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
