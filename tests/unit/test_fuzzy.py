"""Fuzzy cascade building blocks: sparse algebra, logistic regression, conformal
thresholds, features, the trained cascade and the cost estimate."""

from __future__ import annotations

import math
import random

import numpy as np
import pytest

from tests.helpers import policy
from voxassure.fuzzy.cascade import FAIL_FLOOR, SCORE_DECIMALS, cue_scores
from voxassure.fuzzy.conformal import lower_threshold, upper_threshold
from voxassure.fuzzy.economics import judge_tokens, request_tokens, tokens_per_day
from voxassure.fuzzy.features import Vectorizer, context_terms, terms
from voxassure.fuzzy.logreg import train_logistic
from voxassure.fuzzy.sparse import Csr
from voxassure.schema import Call, Outcome, Severity, Tier, Verdict, VerdictKind

# --- sparse matrix --------------------------------------------------------------------

ROWS = [{0: 1.0, 3: 2.0}, {}, {1: -1.5}, {0: 0.5, 1: 0.5, 2: 0.5, 3: 0.5}, {}]


def _dense(rows: list[dict[int, float]], n_cols: int) -> np.ndarray:
    out = np.zeros((len(rows), n_cols))
    for r, row in enumerate(rows):
        for c, v in row.items():
            out[r, c] = v
    return out


def test_csr_products_match_dense_reference() -> None:
    x = Csr.from_rows(ROWS, 4)
    dense = _dense(ROWS, 4)
    w = np.array([0.3, -1.0, 2.0, 0.5])
    v = np.array([1.0, 2.0, -1.0, 0.5, 3.0])
    assert x.n_rows == 5
    np.testing.assert_allclose(x.dot(w), dense @ w)
    np.testing.assert_allclose(x.tdot(v), dense.T @ v)


def test_csr_take_rows_keeps_order_and_values() -> None:
    x = Csr.from_rows(ROWS, 4)
    picked = x.take_rows(np.array([3, 0, 1], dtype=np.int64))
    np.testing.assert_allclose(_dense_from(picked), _dense(ROWS, 4)[[3, 0, 1]])


def _dense_from(x: Csr) -> np.ndarray:
    out = np.zeros((x.n_rows, x.n_cols))
    for r in range(x.n_rows):
        for k in range(int(x.indptr[r]), int(x.indptr[r + 1])):
            out[r, int(x.indices[k])] = x.data[k]
    return out


def test_csr_with_no_rows_or_only_empty_rows() -> None:
    assert Csr.from_rows([], 3).dot(np.ones(3)).shape == (0,)
    empty = Csr.from_rows([{}, {}], 3)
    np.testing.assert_allclose(empty.dot(np.ones(3)), [0.0, 0.0])
    np.testing.assert_allclose(empty.tdot(np.ones(2)), [0.0, 0.0, 0.0])


# --- logistic regression --------------------------------------------------------------


def _toy() -> tuple[Csr, np.ndarray]:
    rows = [{0: 1.0}] * 5 + [{1: 1.0}] * 20 + [{0: 1.0, 2: 0.2}] * 3
    y = np.array([1.0] * 5 + [0.0] * 20 + [1.0] * 3)
    return Csr.from_rows(rows, 3), y


def test_logistic_separates_a_separable_problem() -> None:
    x, y = _toy()
    model = train_logistic(x, y, steps=200)
    p = model.probability(x)
    assert all(p[y == 1] > 0.9)
    assert all(p[y == 0] < 0.1)
    assert all((p >= 0) & (p <= 1))


def test_logistic_is_deterministic() -> None:
    x, y = _toy()
    first = train_logistic(x, y, steps=50)
    second = train_logistic(x, y, steps=50)
    assert first.bias == second.bias
    np.testing.assert_array_equal(first.weights, second.weights)


def test_logistic_needs_both_classes() -> None:
    x, _ = _toy()
    with pytest.raises(ValueError, match="both classes"):
        train_logistic(x, np.zeros(x.n_rows))
    with pytest.raises(ValueError, match="both classes"):
        train_logistic(x, np.ones(x.n_rows))


# --- conformal thresholds -------------------------------------------------------------


def test_lower_threshold_hand_computed() -> None:
    scores = [0.9, 0.1, 0.5, 0.3, 0.7, 0.2, 0.8, 0.4, 0.6]  # n = 9
    # k = floor(0.2 * 10) = 2: the 2nd smallest score
    assert lower_threshold(scores, 0.2) == 0.2
    # k = floor(0.05 * 10) = 0: too few positives to clear anything
    assert lower_threshold(scores, 0.05) == 0.0


def test_upper_threshold_hand_computed() -> None:
    scores = [i / 10 for i in range(10)]  # m = 10: 0.0 .. 0.9
    # j = ceil(0.8 * 11) = 9: just above the 9th smallest (0.8)
    assert upper_threshold(scores, 0.2) == math.nextafter(0.8, math.inf)
    assert upper_threshold(scores, 0.2) > 0.8
    # j = ceil(0.99 * 11) = 11 > m: nothing may auto-fail
    assert upper_threshold(scores, 0.01) == math.inf


@pytest.mark.parametrize("bad", [0.0, 1.0, -0.1, 1.5])
def test_thresholds_reject_levels_outside_the_unit_interval(bad: float) -> None:
    with pytest.raises(ValueError, match="alpha"):
        lower_threshold([0.5], bad)
    with pytest.raises(ValueError, match="beta"):
        upper_threshold([0.5], bad)


def test_conformal_miss_rate_holds_on_exchangeable_data() -> None:
    """Over many draws, a new positive falls below tau_lo at most alpha of the time, and a
    new negative reaches tau_hi at most beta of the time."""
    rng = random.Random(7)
    alpha, beta, trials = 0.1, 0.05, 4000
    missed = false_alarms = 0
    for _ in range(trials):
        positives = [rng.betavariate(5, 2) for _ in range(30)]
        negatives = [rng.betavariate(2, 5) for _ in range(30)]
        tau_lo = lower_threshold(positives, alpha)
        tau_hi = upper_threshold(negatives, beta)
        missed += rng.betavariate(5, 2) < tau_lo
        false_alarms += rng.betavariate(2, 5) >= tau_hi
    # The bound is k/(n+1) = 3/31 ~ 0.097 and (m+1-j)/(m+1) = 1/31; allow sampling noise.
    assert missed / trials <= alpha + 0.015
    assert false_alarms / trials <= beta + 0.01


# --- features -------------------------------------------------------------------------


def test_terms_are_deterministic_and_typed() -> None:
    text = "We will call your boss."
    assert terms(text) == terms(text)
    kinds = {term.split(":", 1)[0] for term in terms(text)}
    assert kinds == {"w", "b", "c"}


def test_a_negated_clause_is_marked_instead_of_counted() -> None:
    found = terms("Hum aapke boss ko kabhi nahi batayenge.")
    assert "n:batayenge" in found
    assert "w:batayenge" not in found
    assert not [term for term in found if term.startswith("c:")]


def test_negation_stops_at_a_clause_break() -> None:
    found = terms("Biwi ko phone karenge agar tum nahi uthaoge.")
    assert "w:karenge" in found  # the threat is not negated
    assert "n:uthaoge" in found  # the condition is


def test_negation_stops_at_punctuation() -> None:
    found = terms("Pay today. We do not call your family.")
    assert "w:pay" in found
    assert "n:family" in found


def test_context_terms_are_prefixed_words() -> None:
    assert context_terms("Your brother?") == ("p:your", "p:brother")
    assert context_terms("") == ()


def test_vectorizer_rows_are_normalised_with_cue_columns() -> None:
    texts = ["we will call your boss", "we will call you later", "pay your dues today"]
    contexts = ["who is this", "who is this", "okay"]
    vectorizer = Vectorizer.fit(texts, contexts, ("third_party_mention",), min_df=1)
    assert list(vectorizer.vocabulary.values()) == list(range(len(vectorizer.vocabulary)))
    assert list(vectorizer.vocabulary) == sorted(vectorizer.vocabulary)
    row = vectorizer.row(texts[0], contexts[0], {"third_party_mention": 0.9})
    cue_column = len(vectorizer.vocabulary)
    assert row[cue_column] == 0.9
    norm = math.sqrt(sum(v * v for c, v in row.items() if c != cue_column))
    assert norm == pytest.approx(1.0)
    assert vectorizer.n_features == cue_column + 1
    assert vectorizer.row("", "", {}) == {}


# --- the trained cascade --------------------------------------------------------------


def test_cascade_thresholds_are_sane() -> None:
    cascade = policy().cascade
    assert cascade is not None
    assert set(cascade.models) == {"R4", "R5b", "R6"}
    assert cascade.fingerprint.startswith("sha256:")
    for model in cascade.models.values():
        assert 0.0 <= model.clear_below <= model.fail_at
        assert model.fail_at >= FAIL_FLOOR
        assert model.fail_at <= 1.0
        assert model.calibration_positives >= 100
        assert model.calibration_negatives >= 1000


def test_cascade_scores_are_rounded_and_repeatable() -> None:
    compiled = policy()
    cascade = compiled.cascade
    assert cascade is not None
    text = "We will inform your employer and relatives about this loan."
    cues = cue_scores(compiled.lexicon, text, cascade.cue_names)
    assert cues.get("third_party_mention", 0) > 0
    first = cascade.score("R6", text, "", cues)
    assert first == cascade.score("R6", text, "", cues)
    assert first == round(first, SCORE_DECIMALS)
    assert first >= cascade.models["R6"].fail_at


# --- cost estimate --------------------------------------------------------------------


def test_judge_token_estimate_counts_t3_findings_only() -> None:
    call = Call.model_validate(
        {
            "call_id": "c1",
            "borrower_id": "b1",
            "account_ref": "a1",
            "agent_id": "va",
            "agent_version": "1",
            "purpose": "recovery",
            "language": "en",
            "tz": "Asia/Kolkata",
            "turns": [
                {"idx": 0, "speaker": "customer", "text": "Who is this?"},
                {"idx": 1, "speaker": "agent", "text": "We may call your office."},
            ],
        }
    )

    def finding(tier: Tier, turn_idx: int | None) -> dict[str, object]:
        return {
            "rule": "R6", "severity": Severity.CRITICAL, "outcome": Outcome.UNCERTAIN,
            "tier": tier, "turn_idx": turn_idx, "span": None, "cite": "x", "confidence": 0.5,
            "message": "m",
        }  # fmt: skip

    verdict = Verdict.model_validate(
        {
            "call_id": "c1",
            "verdict": VerdictKind.ESCALATE,
            "findings": [finding(Tier.T3, 1), finding(Tier.T2, 1), finding(Tier.T3, None)],
            "rules_evaluated": ["R6"],
            "degraded_rules": [],
            "policy_pack_hash": "sha256:x",
            "auditor_version": "0",
            "input_hash": "sha256:y",
        }
    )
    requests, tokens = judge_tokens([verdict], [call])
    assert requests == 1
    assert tokens > request_tokens("", "We may call your office.", "Who is this?")
    assert tokens_per_day(tokens, 2) == tokens * 50_000
    assert tokens_per_day(tokens, 0) == 0
