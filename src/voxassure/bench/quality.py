"""Quality, calibration, cascade economics and assurance numbers from one labelled run.

Everything here is read from the run's own outputs (metrics, statement) or recomputed
from the cascade's calibration scores and the run's redacted calls (curves.py), so the
benchmark files agree with out/ and report.html by construction.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from voxassure.eval.metrics import load_labels
from voxassure.fuzzy.curves import (
    achieved_miss,
    batch_turns,
    calibration_turns,
    cost_recall,
    reliability,
)
from voxassure.policy.compiler import CompiledPolicy
from voxassure.runner import RunOutcome
from voxassure.statement import SPLIT_ORDER


def generalisation_gap(recall_summary: dict[str, Any]) -> dict[str, Any]:
    """Dev minus held-out, for caught recall and FAIL precision, per rule kind."""
    by_split = recall_summary["by_split"]
    if "dev" not in by_split or "heldout" not in by_split:
        return {}
    gap: dict[str, Any] = {}
    for kind in ("exact", "fuzzy"):
        dev, held = by_split["dev"][kind], by_split["heldout"][kind]
        gap[kind] = {
            measure: {
                "dev": dev[measure],
                "heldout": held[measure],
                "gap": round(dev[measure] - held[measure], 4)
                if dev[measure] is not None and held[measure] is not None
                else None,
            }
            for measure in ("recall_caught", "precision_fail")
        }
    return gap


def batch_curves(
    policy: CompiledPolicy, outcome: RunOutcome, labels_path: Path
) -> dict[str, list[dict[str, Any]]]:
    """The cost-recall curve on the batch itself, per split and for all splits together."""
    cascade = policy.cascade
    assert cascade is not None
    labels = load_labels(labels_path)
    split_of = {label.call_id: label.split for label in labels}
    violations = {label.call_id: [v.model_dump() for v in label.violations] for label in labels}
    calls = list(outcome.calls.values())
    rules = policy.fuzzy_rules
    curves = {"all": cost_recall(cascade, rules, batch_turns(policy, calls, violations))}
    for split in SPLIT_ORDER:
        subset = [call for call in calls if split_of.get(call.call_id) == split]
        if subset:
            turns = batch_turns(policy, subset, violations)
            curves[split] = cost_recall(cascade, rules, turns)
    return curves


def quality(policy: CompiledPolicy, outcome: RunOutcome, labels_path: Path) -> dict[str, Any]:
    metrics = outcome.metrics
    if metrics is None:
        raise ValueError("the quality benchmark needs a labelled input (labels.jsonl)")
    cascade = policy.cascade
    assert cascade is not None
    rules = policy.fuzzy_rules
    statement = outcome.statement
    return {
        "calls": statement["calls_audited"],
        "scoring": metrics["scoring"],
        "per_rule": metrics["rules"],
        "verdicts_by_truth": metrics["verdicts_by_truth"],
        "pooled": statement["recall_summary"],
        "generalisation_gap": generalisation_gap(statement["recall_summary"]),
        "cascade": {
            "operating_point": statement["fuzzy"],
            "cost_recall_calibration": cost_recall(
                cascade, rules, calibration_turns(cascade, rules)
            ),
            "cost_recall_batch": batch_curves(policy, outcome, labels_path),
            "reliability": reliability(cascade, rules),
            "alpha_vs_achieved_miss": achieved_miss(metrics, rules),
            "curve_method": "sweep alpha; a call goes to T3 if any agent turn scores in "
            "[tau_lo, fail_at) for any fuzzy rule; recall = violating turns scoring >= tau_lo",
        },
        "economics": {
            "escalated_share": statement["review"]["escalated_share"],
            "judge_requests": statement["review"]["judge_requests"],
            "judge_tokens_estimate": statement["review"]["judge_tokens_estimate"],
            "judge_tokens_per_day_estimate": statement["review"]["judge_tokens_per_day_estimate"],
        },
    }


def assurance(outcome: RunOutcome) -> dict[str, Any]:
    statement = outcome.statement
    alarms = [alarm for alarm in statement["drift"]["alarms"] if alarm["alarm"]]
    return {
        "health": statement["health"],
        "canaries": statement["canaries"],
        "unflagged_sampling": statement["unflagged"],
        "drift": {
            "baseline": statement["drift"]["baseline"],
            "alarms": alarms,
            "detection_delay": [
                {"rule": a["rule"], "version": a["version"], **(a["detection"] or {})}
                for a in alarms
            ],
        },
        "invariant_breaches": statement["invariant_breaches"],
        "audit_log": statement["audit_log"],
    }
