"""
Extraction eval: how well does extract_meeting_intelligence find the
decisions, action items and gaps planted in each transcript?

Predicted items are matched one-to-one to gold items by embedding
similarity; borderline pairs are confirmed by a Gemini matcher. Then:
  precision / recall / F1 per item type (micro-averaged over the dataset)
  field accuracy on matched pairs (owner, assignee, due_date, risk_level...)
  meeting_date accuracy, decision-confidence calibration (ECE)
Gaps are subjective, so unmatched predicted gaps are also judged for
plausibility ("lenient precision").

    python -m evals.run_extraction
    python -m evals.run_extraction --refresh   # re-run the pipeline, ignoring cached outputs
"""
from __future__ import annotations

import argparse

from pydantic import BaseModel

from evals.common import eval_settings, gemini_json_cached, gemini_usage, load_dataset, pct, write_results
from evals import metrics as M
from evals import pipeline as P

from app.core.config import settings

ACCEPT, REVIEW = 0.85, 0.55
TYPES = {  # type -> (prediction text field, gold text field)
    "decisions": ("text", "text"),
    "action_items": ("text", "text"),
    "gaps": ("description", "description"),
}


class SameItemVerdicts(BaseModel):
    same: list[bool]


class GapVerdict(BaseModel):
    supported: bool
    reason: str


class GapVerdicts(BaseModel):
    verdicts: list[GapVerdict]


def cosine_matrix(a: list[str], b: list[str]) -> list[list[float]]:
    if not a or not b:
        return [[] for _ in a]
    import numpy as np

    va, vb = np.array(P.embed(a)), np.array(P.embed(b))
    va /= np.linalg.norm(va, axis=1, keepdims=True)
    vb /= np.linalg.norm(vb, axis=1, keepdims=True)
    return (va @ vb.T).tolist()


def confirm_borderline(borderline: list[tuple[str, int, int]], texts: dict) -> dict[tuple[str, int, int], bool]:
    """ONE matcher call per meeting for every borderline pair of every item
    type (free-tier Gemini allows ~20 calls/day per model)."""
    if not borderline:
        return {}
    listing = "\n".join(
        f"{n}. ({kind.replace('_', ' ')}) A: {texts[kind][0][i]}\n   B: {texts[kind][1][j]}"
        for n, (kind, i, j) in enumerate(borderline, 1))
    prompt = (f"Each numbered pair below has two items of the stated kind, extracted from the same meeting. "
              f"For each pair, answer true if A and B refer to the same underlying item (wording may differ), "
              f"false otherwise. Return exactly {len(borderline)} booleans in order.\n\n{listing}")
    v, _ = gemini_json_cached("matcher", "matcher", prompt, SameItemVerdicts)
    answers = v.same if len(v.same) == len(borderline) else [False] * len(borderline)
    return dict(zip(borderline, answers))


def judge_extra_gaps(transcript: str, extras: list[str]) -> tuple[list[bool], str | None]:
    if not extras:
        return [], None
    listing = "\n".join(f"{n}. {g}" for n, g in enumerate(extras, 1))
    prompt = (f"Below is a meeting transcript, then risks/gaps a system claims are IMPLIED by it.\n"
              f"For each, decide whether it is a reasonable implied risk or unresolved issue that the transcript "
              f"actually supports (not invented, not a restatement of an explicit decision). "
              f"Return exactly {len(extras)} verdicts in order.\n\nTRANSCRIPT:\n{transcript}\n\nCLAIMED GAPS:\n{listing}")
    v, model = gemini_json_cached("gap_judge", "judge", prompt, GapVerdicts)
    ok = [x.supported for x in v.verdicts] if len(v.verdicts) == len(extras) else [False] * len(extras)
    return ok, model


def evaluate_case(case: dict, *, refresh: bool) -> dict:
    out = P.extract(case["transcript"], case["reference_date"], refresh=refresh)
    pred, gold = out["result"], case["gold"]
    res: dict = {"case": case["id"], "latency_s": out["latency_s"],
                 "meeting_date_correct": M.values_match(pred.get("meeting_date"), gold["meeting_date"]),
                 "types": {}}

    # Similarities for every type first, so all borderline pairs go to the matcher in one call.
    texts, sims, borderline = {}, {}, []
    for kind, (pf, gf) in TYPES.items():
        p_txt, g_txt = [x[pf] for x in pred[kind]], [x[gf] for x in gold[kind]]
        texts[kind], sims[kind] = (p_txt, g_txt), cosine_matrix(p_txt, g_txt)
        borderline += [(kind, i, j) for i, row in enumerate(sims[kind]) for j, s in enumerate(row) if REVIEW <= s < ACCEPT]
    verdicts = confirm_borderline(borderline, texts)
    res["borderline_pairs"] = len(borderline)

    for kind, (pf, gf) in TYPES.items():
        p_items, g_items = pred[kind], gold[kind]
        p_txt, g_txt = texts[kind]
        matches = M.greedy_match(sims[kind], accept_threshold=ACCEPT, review_threshold=REVIEW,
                                 confirm=lambda pairs, k=kind: [verdicts.get((k, i, j), False) for i, j in pairs])
        pairs = [(p_items[i], g_items[j]) for i, j, _ in matches]
        t = {"tp": len(matches), "n_pred": len(p_items), "n_gold": len(g_items),
             "matched": [{"pred": p_txt[i], "gold": g_txt[j], "sim": round(s, 3)} for i, j, s in matches],
             "missed": [g_txt[j] for j in range(len(g_txt)) if j not in {m[1] for m in matches}],
             "extra": [p_txt[i] for i in range(len(p_txt)) if i not in {m[0] for m in matches}],
             "fields": {}}
        if kind == "decisions":
            t["fields"]["owner"] = [M.names_match(p["owner"], g["owner"]) for p, g in pairs]
            matched_idx = {m[0] for m in matches}
            t["confidence"] = [(float(p["confidence"]), i in matched_idx) for i, p in enumerate(p_items)]
        elif kind == "action_items":
            t["fields"]["assignee"] = [M.names_match(p["assignee"], g["assignee"]) for p, g in pairs]
            t["fields"]["due_date"] = [M.values_match(p["due_date"], g["due_date"]) for p, g in pairs]
            t["fields"]["depends_on_presence"] = [(p["depends_on"] is None) == (g["depends_on"] is None) for p, g in pairs]
        else:
            t["fields"]["risk_level"] = [M.values_match(p["risk_level"], g["risk_level"]) for p, g in pairs]
            t["extra_supported"], res["gap_judge_model"] = judge_extra_gaps(case["transcript"], t["extra"])
        res["types"][kind] = t
    return res


def summarize(rows: list[dict]) -> dict:
    s: dict = {"meeting_date_accuracy": M.mean([r["meeting_date_correct"] for r in rows]),
               "mean_latency_s": M.mean([r["latency_s"] for r in rows])}
    for kind in TYPES:
        ts = [r["types"][kind] for r in rows]
        tp, npred, ngold = (sum(t[x] for t in ts) for x in ("tp", "n_pred", "n_gold"))
        entry = {**M.prf(tp, npred, ngold), "tp": tp, "n_pred": npred, "n_gold": ngold, "fields": {}}
        for field in ts[0]["fields"]:
            vals = [v for t in ts for v in t["fields"][field]]
            entry["fields"][field] = {"accuracy": M.mean(vals), "n": len(vals)}
        if kind == "decisions":
            conf = [c for t in ts for c in t["confidence"]]
            entry["confidence_ece"] = M.expected_calibration_error([c for c, _ in conf], [ok for _, ok in conf])
            entry["mean_confidence"] = M.mean([c for c, _ in conf])
        if kind == "gaps":
            supported = sum(sum(t["extra_supported"]) for t in ts)
            entry["lenient_precision"] = (tp + supported) / npred if npred else 1.0
        s[kind] = entry
    return s


def to_markdown(res: dict) -> str:
    s = res["summary"]
    out = [f"# Extraction eval — {res['dataset']}", "",
           f"model={res['params']['model']}, temperature={res['params']['temperature']}, "
           f"{len(res['cases'])} transcripts, mean latency {s['mean_latency_s']:.1f}s, "
           f"meeting_date accuracy {pct(s['meeting_date_accuracy'])}", "",
           "| type | precision | recall | F1 | predicted | gold | matched |", "|---|---|---|---|---|---|---|"]
    for kind in TYPES:
        e = s[kind]
        out.append(f"| {kind} | {pct(e['precision'])} | {pct(e['recall'])} | {pct(e['f1'])} | {e['n_pred']} | {e['n_gold']} | {e['tp']} |")
    out += ["", "## Field accuracy on matched items", "", "| type | field | accuracy | n |", "|---|---|---|---|"]
    for kind in TYPES:
        for f, v in s[kind]["fields"].items():
            out.append(f"| {kind} | {f} | {pct(v['accuracy'])} | {v['n']} |")
    d, g = s["decisions"], s["gaps"]
    out += ["", f"- Decision confidence: mean {d['mean_confidence']:.2f}, ECE {d['confidence_ece']:.3f} (lower is better calibrated)",
            f"- Gaps: strict precision {pct(g['precision'])}, lenient precision {pct(g['lenient_precision'])} "
            "(unplanted gaps the judge found reasonable count as correct)", "", "## Misses and extras per transcript", ""]
    for r in res["cases"]:
        for kind, t in r["types"].items():
            for x in t["missed"]:
                out.append(f"- `{r['case']}` MISSED {kind}: {x}")
            for x in t["extra"]:
                out.append(f"- `{r['case']}` EXTRA {kind}: {x}")
    judges = sorted({r.get("gap_judge_model") for r in res["cases"] if r.get("gap_judge_model")})
    out += ["", "## Usage", "", f"- pipeline (estimated): `{res['usage']}`",
            f"- gemini this run (cached calls not counted): `{res['gemini_usage']}`",
            f"- gap judge model(s): {', '.join(judges) or 'n/a'}", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="synthetic_v1")
    ap.add_argument("--refresh", action="store_true", help="re-run extraction instead of using cached outputs")
    args = ap.parse_args()

    cases = load_dataset(args.dataset)
    rows = []
    for c in cases:
        print(f"  {c['id']}: extracting", flush=True)
        rows.append(evaluate_case(c, refresh=args.refresh))
    res = {"dataset": args.dataset,
           "params": {"model": settings.openai_extraction_model, "temperature": settings.openai_temperature,
                      "accept_threshold": ACCEPT, "review_threshold": REVIEW,
                      "matcher": eval_settings.eval_matcher_model, "judge": eval_settings.eval_judge_model},
           "summary": summarize(rows), "cases": rows, "usage": P.usage.summary(),
           "gemini_usage": gemini_usage.by_model}
    md = to_markdown(res)
    path = write_results("extraction", res, md)
    print(md.split("## Misses")[0])
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
