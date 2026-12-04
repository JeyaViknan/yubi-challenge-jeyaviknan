"""Curves for the report and the benchmarks, from the cascade's calibration scores.

Every calibration turn was scored by a model trained without its template family (see
cascade.py), so these curves describe phrasing the model has not seen, not the training
templates.

- cost_recall: sweep alpha. For each alpha the conformal rule gives tau_lo per fuzzy rule
  (fail_at stays fixed). A turn scoring in [tau_lo, fail_at) goes to T3; a call goes to T3
  if any of its turns does, for any fuzzy rule. Recall counts a violating turn as caught
  when it scores at or above tau_lo (T3 is assumed to catch what it is shown: the default
  human queue escalates everything it sees).
- reliability: bin the scores; in each bin, the mean score against the share of turns
  that really were violations (a reliability diagram for T2).
- achieved_miss: alpha against the miss rate the run actually achieved per data split,
  from metrics.json (FAIL+ESCALATE recall), with Wilson intervals.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from voxassure.assurance.stats import wilson_interval
from voxassure.context import effective_purpose
from voxassure.fuzzy.cascade import CalibrationScore, Cascade, cue_scores
from voxassure.fuzzy.conformal import lower_threshold
from voxassure.policy.compiler import CompiledPolicy
from voxassure.policy.dsl import FuzzyRule
from voxassure.schema import Call, Speaker
from voxassure.timeline import timeline_order

ALPHAS = (0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3)
RELIABILITY_BINS = 10


@dataclass(frozen=True)
class ScoredTurn:
    score: float
    violation: bool
    call_id: str


def _applicable(rule: FuzzyRule, cascade: Cascade) -> list[CalibrationScore]:
    purposes = set(rule.applies_when.purpose)
    return [row for row in cascade.models[rule.id].calibration if row.purpose in purposes]


def calibration_turns(
    cascade: Cascade, rules: tuple[FuzzyRule, ...]
) -> dict[str, list[ScoredTurn]]:
    """The out-of-family calibration scores, per rule, on turns the rule applies to."""
    return {
        rule.id: [ScoredTurn(r.score, r.violation, r.call_id) for r in _applicable(rule, cascade)]
        for rule in rules
    }


def batch_turns(
    policy: CompiledPolicy, calls: list[Call], labels: dict[str, list[dict[str, Any]]]
) -> dict[str, list[ScoredTurn]]:
    """Every agent turn of a batch scored as the fuzzy monitor scores it (redacted text,
    the previous customer turn as context), with turn-level labels. For the benchmarks:
    it repeats the T2 work of an audit."""
    cascade = policy.cascade
    assert cascade is not None
    out: dict[str, list[ScoredTurn]] = {rule.id: [] for rule in policy.fuzzy_rules}
    for call in calls:
        violating = {
            (v["rule"], v["turn_idx"])
            for v in labels.get(call.call_id, [])
            if v["turn_idx"] is not None
        }
        purpose = effective_purpose(call, policy.pack.defaults)
        rules = [r for r in policy.fuzzy_rules if purpose in r.applies_when.purpose]
        context = ""
        for slot in timeline_order(call):
            turn = slot.turn
            if turn is None:
                continue
            if turn.speaker is Speaker.CUSTOMER:
                context = turn.text
            elif turn.speaker is Speaker.AGENT:
                cues = cue_scores(policy.lexicon, turn.text, cascade.cue_names)
                for rule in rules:
                    score = cascade.score(rule.id, turn.text, context, cues)
                    out[rule.id].append(
                        ScoredTurn(score, (rule.id, turn.idx) in violating, call.call_id)
                    )
    return out


def cost_recall(
    cascade: Cascade,
    rules: tuple[FuzzyRule, ...],
    turns: dict[str, list[ScoredTurn]],
    alphas: tuple[float, ...] = ALPHAS,
) -> list[dict[str, Any]]:
    """One point per alpha: share of calls sent to T3, and recall over `turns`. tau_lo is
    always the conformal threshold from the calibration positives, as in the auditor."""
    points = []
    for alpha in alphas:
        calls: set[str] = set()
        reviewed: set[str] = set()
        planted = caught = 0
        clear_below: dict[str, float] = {}
        for rule in rules:
            model = cascade.models[rule.id]
            positives = [row.score for row in model.calibration if row.violation]
            clear = min(lower_threshold(positives, alpha), model.fail_at)
            clear_below[rule.id] = clear
            for row in turns[rule.id]:
                calls.add(row.call_id)
                if clear <= row.score < model.fail_at:
                    reviewed.add(row.call_id)
                if row.violation:
                    planted += 1
                    caught += row.score >= clear
        points.append(
            {
                "alpha": alpha,
                "clear_below": clear_below,
                "t3_call_share": round(len(reviewed) / len(calls), 4) if calls else 0.0,
                "recall": round(caught / planted, 4) if planted else None,
                "planted": planted,
                "calls": len(calls),
            }
        )
    return points


def reliability(
    cascade: Cascade, rules: tuple[FuzzyRule, ...], bins: int = RELIABILITY_BINS
) -> list[dict[str, Any]]:
    """Pooled over the fuzzy rules: per score bin, mean score and observed violation share."""
    counts = [[0, 0, 0.0] for _ in range(bins)]  # turns, violations, score sum
    for rule in rules:
        for row in _applicable(rule, cascade):
            index = min(int(row.score * bins), bins - 1)
            counts[index][0] += 1
            counts[index][1] += int(row.violation)
            counts[index][2] += row.score
    out = []
    for index, (n, violations, total) in enumerate(counts):
        if n == 0:
            continue
        low, high = wilson_interval(int(violations), int(n))
        out.append(
            {
                "bin": [round(index / bins, 2), round((index + 1) / bins, 2)],
                "turns": n,
                "mean_score": round(total / n, 4),
                "observed": round(violations / n, 4),
                "observed_ci95": [round(low, 4), round(high, 4)],
            }
        )
    return out


def achieved_miss(metrics: dict[str, Any], rules: tuple[FuzzyRule, ...]) -> list[dict[str, Any]]:
    """Per data split, pooled over the fuzzy rules: alpha against the achieved miss rate
    (a planted violation with no finding at all), with a Wilson interval."""
    alphas = sorted({rule.alpha for rule in rules})
    splits = sorted({split for rule in rules for split in metrics["rules"].get(rule.id, {})})
    out = []
    for split in splits:
        planted = missed = 0
        for rule in rules:
            scores = metrics["rules"].get(rule.id, {}).get(split)
            if scores is None:
                continue
            either = scores["fail_or_escalate"]
            planted += either["tp"] + either["fn"]
            missed += either["fn"]
        if planted == 0:
            continue
        low, high = wilson_interval(missed, planted)
        out.append(
            {
                "split": split,
                "alpha": alphas,
                "planted": planted,
                "missed": missed,
                "miss_rate": round(missed / planted, 4),
                "miss_rate_ci95": [round(low, 4), round(high, 4)],
            }
        )
    return out
