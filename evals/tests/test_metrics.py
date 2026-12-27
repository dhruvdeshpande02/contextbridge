"""Hand-worked checks for evals/metrics.py — a wrong number in a report should
never come from the metric code itself."""
import math

import pytest

from evals import metrics as m


# ── span finding ─────────────────────────────────────────────────────────────

def test_find_span_ignores_case_whitespace_and_curly_quotes():
    text = "Alice:  We’ll SHIP\n by Friday.\nBob: ok"
    span = m.find_span(text, "we'll ship by friday")
    assert span is not None
    assert text[span[0]:span[1]] == "We’ll SHIP\n by Friday"


def test_find_span_missing_returns_none():
    assert m.find_span("Alice: hello", "goodbye") is None
    assert m.find_span("Alice: hello", "   ") is None


def test_covers_uses_fraction_of_evidence():
    ev = (100, 200)                       # 100 chars
    assert m.covers((0, 150), ev)         # 50 chars = exactly half
    assert not m.covers((0, 149), ev)     # 49 chars
    assert m.covers((90, 300), ev)        # fully inside


# ── retrieval ────────────────────────────────────────────────────────────────

RELS = [False, True, False, True, False]  # relevant at ranks 2 and 4


def test_hit_precision_rr():
    assert m.hit_at_k(RELS, 1) == 0.0
    assert m.hit_at_k(RELS, 2) == 1.0
    assert m.precision_at_k(RELS, 5) == pytest.approx(0.4)
    assert m.precision_at_k(RELS, 2) == pytest.approx(0.5)
    assert m.reciprocal_rank(RELS) == pytest.approx(0.5)
    assert m.reciprocal_rank([False, False]) == 0.0


def test_precision_divides_by_k_even_if_fewer_results():
    assert m.precision_at_k([True], 5) == pytest.approx(0.2)


def test_ndcg_hand_worked():
    # DCG = 1/log2(3) + 1/log2(5); ideal (2 relevant) = 1/log2(2) + 1/log2(3)
    dcg = 1 / math.log2(3) + 1 / math.log2(5)
    ideal = 1 + 1 / math.log2(3)
    assert m.ndcg_at_k(RELS, 5, n_relevant=2) == pytest.approx(dcg / ideal)
    assert m.ndcg_at_k([True, True], 5, n_relevant=2) == pytest.approx(1.0)
    assert m.ndcg_at_k([False], 5, n_relevant=0) == 0.0


# ── extraction matching ──────────────────────────────────────────────────────

def test_greedy_match_accepts_reviews_and_rejects():
    sim = [
        [0.95, 0.20],   # pred0 ~ gold0 clearly
        [0.90, 0.70],   # pred1 wants gold0 too (taken) -> borderline gold1
        [0.10, 0.50],   # pred2 below review threshold
    ]
    asked = []

    def confirm(pairs):
        asked.extend(pairs)
        return [True] * len(pairs)

    matches = m.greedy_match(sim, accept_threshold=0.85, review_threshold=0.6, confirm=confirm)
    assert [(i, j) for i, j, _ in matches] == [(0, 0), (1, 1)]
    assert asked == [(1, 1)]


def test_greedy_match_rejected_borderline():
    matches = m.greedy_match([[0.7]], accept_threshold=0.85, review_threshold=0.6, confirm=lambda p: [False])
    assert matches == []


def test_prf():
    assert m.prf(2, 4, 3) == pytest.approx({"precision": 0.5, "recall": 2 / 3, "f1": 4 / 7})
    assert m.prf(0, 0, 0) == {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    assert m.prf(0, 0, 2)["recall"] == 0.0


def test_names_and_values_match():
    assert m.names_match("Bob", "bob smith")
    assert m.names_match(None, None)
    assert not m.names_match("Bob", None)
    assert not m.names_match("Alice", "Bob")
    assert m.values_match("2026-07-08", "2026-07-08")
    assert not m.values_match("2026-07-08", "2026-07-09")
    assert m.values_match(None, None)


# ── calibration ──────────────────────────────────────────────────────────────

def test_ece_hand_worked():
    # bin [0.8,1.0]: conf 0.9,0.9 acc 0.5 -> |0.5-0.9| * 2/4
    # bin [0.2,0.4): conf 0.3,0.3 acc 0.5 -> |0.5-0.3| * 2/4
    ece = m.expected_calibration_error([0.9, 0.9, 0.3, 0.3], [True, False, True, False], n_bins=5)
    assert ece == pytest.approx(0.5 * 0.4 + 0.5 * 0.2)
    assert m.expected_calibration_error([1.0], [True]) == pytest.approx(0.0)
