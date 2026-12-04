"""A bound on what the auditor missed: sample unflagged (PASS) calls and check them.

Reviewers (or, in labelled mode, the labels) look at a random sample of n PASS calls and
find k with a real violation. The one-sided 95% Clopper-Pearson upper bound on k / n is
then a bound on the violation rate among all unflagged calls. With k = 0 it is about 3/n
(the rule of three), so 300 sampled calls bound the miss rate at about 1%.

The sample is drawn with a seed derived from the batch content, so it is reproducible
and cannot be predicted before the batch exists.
"""

from __future__ import annotations

import random
from typing import Any

from voxassure.assurance.stats import clopper_pearson_upper
from voxassure.schema import Label, Verdict, VerdictKind

REVIEW_SAMPLE_SIZE = 300
CONFIDENCE = 0.95
FORMULA = (
    "upper bound = the rate u with P(Binomial(n, u) <= k) = 0.05, where n = calls reviewed "
    "and k = calls found with a violation; for k = 0, u = 1 - 0.05^(1/n), about 3/n"
)


def review_sample(verdicts: list[Verdict], batch_hash: str) -> list[Verdict]:
    """Up to REVIEW_SAMPLE_SIZE unflagged calls, in batch order."""
    unflagged = [v for v in verdicts if v.verdict is VerdictKind.PASS]
    size = min(REVIEW_SAMPLE_SIZE, len(unflagged))
    rng = random.Random(f"{batch_hash}:review-sample")
    chosen = sorted(rng.sample(range(len(unflagged)), size))
    return [unflagged[i] for i in chosen]


def review_records(sample: list[Verdict]) -> list[dict[str, Any]]:
    return [
        {"call_id": v.call_id, "verdict": v.verdict.value, "input_hash": v.input_hash,
         "reviewer_found_violation": None}
        for v in sample
    ]  # fmt: skip


def sampling_bound(sample: list[Verdict], labels: list[Label]) -> dict[str, Any]:
    """Labelled mode: the labels play the reviewers."""
    violating = {label.call_id for label in labels if label.violations}
    found = sum(1 for v in sample if v.call_id in violating)
    return {
        "unflagged_sampled": len(sample),
        "violations_found": found,
        "upper_bound": round(clopper_pearson_upper(found, len(sample), CONFIDENCE), 4),
        "confidence": CONFIDENCE,
        "method": "one-sided Clopper-Pearson",
    }
