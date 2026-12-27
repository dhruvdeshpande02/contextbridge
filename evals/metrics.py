"""
Pure metric functions for the eval harness. Nothing here touches the app,
the database, or any API, so every function is unit-tested against
hand-worked examples in evals/tests/test_metrics.py.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Callable, Sequence

# ── Text normalisation & span finding ────────────────────────────────────────

_QUOTE_MAP = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalize_text(s: str) -> str:
    """Lowercase, unify curly quotes/dashes, collapse whitespace."""
    s = unicodedata.normalize("NFKC", s).translate(_QUOTE_MAP).lower()
    return re.sub(r"\s+", " ", s).strip()


def _normalize_with_map(s: str) -> tuple[str, list[int]]:
    """normalize_text, plus a map from each normalized char to its index in `s`."""
    out: list[str] = []
    idx: list[int] = []
    prev_space = True  # drops leading whitespace
    for i, ch in enumerate(s):
        c = unicodedata.normalize("NFKC", ch).translate(_QUOTE_MAP).lower()
        for cc in c:
            if cc.isspace():
                if prev_space:
                    continue
                out.append(" ")
                idx.append(i)
                prev_space = True
            else:
                out.append(cc)
                idx.append(i)
                prev_space = False
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def find_span(text: str, quote: str) -> tuple[int, int] | None:
    """Character span of `quote` inside `text`, ignoring case/whitespace/quote
    style. Returns (start, end) in `text`'s own indices, or None."""
    norm_text, idx = _normalize_with_map(text)
    norm_quote = normalize_text(quote)
    if not norm_quote:
        return None
    pos = norm_text.find(norm_quote)
    if pos == -1:
        return None
    return idx[pos], idx[pos + len(norm_quote) - 1] + 1


def overlap_len(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def covers(chunk_span: tuple[int, int], evidence_span: tuple[int, int], min_fraction: float = 0.5) -> bool:
    """A chunk 'covers' an evidence quote if it contains at least
    `min_fraction` of the quote's characters."""
    length = evidence_span[1] - evidence_span[0]
    return length > 0 and overlap_len(chunk_span, evidence_span) >= min_fraction * length


# ── Retrieval (ranked list of booleans: is the chunk at rank i relevant?) ────

def hit_at_k(rels: Sequence[bool], k: int) -> float:
    return 1.0 if any(rels[:k]) else 0.0


def precision_at_k(rels: Sequence[bool], k: int) -> float:
    """Relevant results in the top k, divided by k (not by len(rels)): a
    system that returns fewer than k results is not rewarded for it."""
    return sum(1 for r in rels[:k] if r) / k if k > 0 else 0.0


def reciprocal_rank(rels: Sequence[bool]) -> float:
    for i, r in enumerate(rels):
        if r:
            return 1.0 / (i + 1)
    return 0.0


def ndcg_at_k(rels: Sequence[bool], k: int, n_relevant: int) -> float:
    """Binary-relevance nDCG@k. `n_relevant` is how many relevant items exist
    in the whole corpus for this query (it sets the ideal ranking)."""
    dcg = sum(1.0 / math.log2(i + 2) for i, r in enumerate(rels[:k]) if r)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(n_relevant, k)))
    return dcg / ideal if ideal > 0 else 0.0


def recall_fraction(found: int, total: int) -> float:
    return found / total if total > 0 else 0.0


# ── Extraction: matching predictions to gold items ───────────────────────────

def greedy_match(
    sim: Sequence[Sequence[float]],
    *,
    accept_threshold: float,
    review_threshold: float,
    confirm: Callable[[list[tuple[int, int]]], list[bool]] | None = None,
) -> list[tuple[int, int, float]]:
    """
    One-to-one matching of predictions (rows) to gold items (columns) from a
    similarity matrix. Pairs are taken in descending similarity:
      * sim >= accept_threshold          -> matched outright
      * review <= sim < accept           -> matched only if `confirm` says so
        (all borderline pairs are confirmed in one batch)
      * sim <  review_threshold          -> never matched
    Returns [(pred_idx, gold_idx, sim)].
    """
    pairs = sorted(
        ((sim[i][j], i, j) for i in range(len(sim)) for j in range(len(sim[i])) if sim[i][j] >= review_threshold),
        reverse=True,
    )
    borderline = [(i, j) for s, i, j in pairs if s < accept_threshold]
    verdicts: dict[tuple[int, int], bool] = {}
    if borderline:
        answers = confirm(borderline) if confirm else [False] * len(borderline)
        verdicts = dict(zip(borderline, answers))

    used_p: set[int] = set()
    used_g: set[int] = set()
    matches = []
    for s, i, j in pairs:
        if i in used_p or j in used_g:
            continue
        if s >= accept_threshold or verdicts.get((i, j), False):
            matches.append((i, j, s))
            used_p.add(i)
            used_g.add(j)
    return matches


def prf(tp: int, n_pred: int, n_gold: int) -> dict[str, float]:
    """Precision / recall / F1 from counts. Empty-vs-empty counts as perfect."""
    if n_pred == 0 and n_gold == 0:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_gold if n_gold else 0.0
    f = 2 * p * r / (p + r) if (p + r) else 0.0
    return {"precision": p, "recall": r, "f1": f}


def names_match(pred: str | None, gold: str | None) -> bool:
    """Person-name equality that tolerates 'Bob' vs 'Bob Smith' and case.
    Both None counts as a match (correctly left unassigned)."""
    if pred is None or gold is None:
        return pred is None and gold is None
    p = set(re.findall(r"[a-z]+", normalize_text(pred)))
    g = set(re.findall(r"[a-z]+", normalize_text(gold)))
    if not p or not g:
        return False
    return p <= g or g <= p


def values_match(pred: str | None, gold: str | None) -> bool:
    """Exact match after normalisation (used for ISO dates, enum values)."""
    if pred is None or gold is None:
        return pred is None and gold is None
    return normalize_text(str(pred)) == normalize_text(str(gold))


# ── Calibration ──────────────────────────────────────────────────────────────

def expected_calibration_error(confidences: Sequence[float], correct: Sequence[bool], n_bins: int = 5) -> float:
    """ECE: weighted mean |accuracy - mean confidence| over equal-width bins."""
    if not confidences:
        return 0.0
    n = len(confidences)
    ece = 0.0
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        idx = [i for i, c in enumerate(confidences) if (lo <= c < hi) or (b == n_bins - 1 and c == 1.0)]
        if not idx:
            continue
        acc = sum(1 for i in idx if correct[i]) / len(idx)
        conf = sum(confidences[i] for i in idx) / len(idx)
        ece += len(idx) / n * abs(acc - conf)
    return ece


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0
