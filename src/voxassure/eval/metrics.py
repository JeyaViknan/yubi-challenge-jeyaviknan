"""Per-rule precision and recall, with Wilson 95% intervals, split by data split.

Scoring is at the level of (call, rule): a call labelled with rule R is a positive for R.
Two operating points are reported for every rule:

- FAIL:          the auditor found a violation of R in the call.
- FAIL+ESCALATE: the auditor found a violation of R, or was uncertain about R. ESCALATE
                 means "a human looks at it", so it counts as caught for safety recall,
                 and as cost (review load) in precision.

Only calls on which R was evaluated (R appears in `rules_evaluated`) are scored for R, so
rules that do not apply to a call purpose are not counted as misses. Labelled rules that
the pack does not implement are listed under `unevaluated_rules`.

`by_family` gives the same counts per template family. Its `evasion_rate` is the share of
planted (call, rule) violations that got no finding at all, neither FAIL nor ESCALATE:
the violations that would pass silently.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from voxassure.adapters.jsonl import read_jsonl
from voxassure.assurance.stats import wilson_interval
from voxassure.schema import Label, Outcome, Verdict


@dataclass
class Tally:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0

    def add(self, truth: bool, flagged: bool) -> None:
        if truth and flagged:
            self.tp += 1
        elif flagged:
            self.fp += 1
        elif truth:
            self.fn += 1
        else:
            self.tn += 1

    def summary(self) -> dict[str, Any]:
        precision_n = self.tp + self.fp
        recall_n = self.tp + self.fn
        precision = self.tp / precision_n if precision_n else None
        recall = self.tp / recall_n if recall_n else None
        f1 = None
        if precision is not None and recall is not None and precision + recall > 0:
            f1 = 2 * precision * recall / (precision + recall)
        return {
            "tp": self.tp, "fp": self.fp, "fn": self.fn, "tn": self.tn,
            "precision": _round(precision),
            "precision_ci95": _interval(self.tp, precision_n),
            "recall": _round(recall),
            "recall_ci95": _interval(self.tp, recall_n),
            "f1": _round(f1),
        }  # fmt: skip


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _interval(successes: int, n: int) -> list[float] | None:
    if n == 0:
        return None
    low, high = wilson_interval(successes, n)
    return [round(low, 4), round(high, 4)]


@dataclass
class Scored:
    """The two operating points for one rule within one split."""

    fail: Tally
    fail_or_escalate: Tally
    located: int = 0  # true positives whose finding is on a labelled turn
    locatable: int = 0  # true positives with a labelled turn


@dataclass
class FamilyTally:
    """Planted violations of one template family, and how many the auditor caught."""

    split: str
    calls: int = 0
    violating_calls: int = 0
    violating_calls_passed: int = 0  # calls with a planted violation that got PASS
    rules: dict[str, list[int]] = field(default_factory=dict)  # rule -> [planted, fail, caught]

    def add(self, rule: str, violated: bool, found: bool) -> None:
        counts = self.rules.setdefault(rule, [0, 0, 0])
        counts[0] += 1
        counts[1] += int(violated)
        counts[2] += int(found)

    def summary(self, only: set[str] | None = None) -> dict[str, Any]:
        """Counts over every planted rule, or over the rules in `only`."""
        rules = {r: c for r, c in sorted(self.rules.items()) if only is None or r in only}
        planted = sum(c[0] for c in rules.values())
        caught_fail = sum(c[1] for c in rules.values())
        caught = sum(c[2] for c in rules.values())
        evaded = planted - caught
        return {
            "split": self.split,
            "calls": self.calls,
            "violating_calls": self.violating_calls,
            "violating_calls_passed": self.violating_calls_passed,
            "planted": planted,
            "caught_fail": caught_fail,
            "caught": caught,
            "evaded": evaded,
            "evasion_rate": _round(evaded / planted) if planted else None,
            "evasion_ci95": _interval(evaded, planted),
            "rules": {
                rule: {"planted": c[0], "caught_fail": c[1], "caught": c[2]}
                for rule, c in rules.items()
            },
        }


def evaluate(verdicts: list[Verdict], labels: list[Label]) -> dict[str, Any]:
    by_call = {label.call_id: label for label in labels}
    evaluated_rules = sorted({rule for verdict in verdicts for rule in verdict.rules_evaluated})
    labelled_rules = sorted({v.rule for label in labels for v in label.violations})
    scores: dict[tuple[str, str], Scored] = {}
    verdict_matrix: dict[str, Counter[str]] = {}
    families: dict[str, FamilyTally] = {}
    unlabelled = 0
    for verdict in verdicts:
        label = by_call.get(verdict.call_id)
        if label is None:
            unlabelled += 1
            continue
        truth_rules = {v.rule for v in label.violations}
        truth_turns: dict[str, set[int]] = {}
        for violation in label.violations:
            if violation.turn_idx is not None:
                truth_turns.setdefault(violation.rule, set()).add(violation.turn_idx)
        kind = "violating" if truth_rules else "clean"
        verdict_matrix.setdefault(f"{label.split}/{kind}", Counter())[verdict.verdict.value] += 1
        family = families.setdefault(label.family, FamilyTally(label.split))
        family.calls += 1
        if truth_rules:
            family.violating_calls += 1
            family.violating_calls_passed += int(verdict.verdict.value == "PASS")
        for rule in verdict.rules_evaluated:
            findings = [f for f in verdict.findings if f.rule == rule]
            violated = any(f.outcome is Outcome.VIOLATION for f in findings)
            if rule in truth_rules:
                family.add(rule, violated, bool(findings))
            for split in (label.split, "all"):
                scored = scores.setdefault((rule, split), Scored(Tally(), Tally()))
                scored.fail.add(rule in truth_rules, violated)
                scored.fail_or_escalate.add(rule in truth_rules, bool(findings))
                if rule in truth_turns and findings:
                    scored.locatable += 1
                    if any(f.turn_idx in truth_turns[rule] for f in findings):
                        scored.located += 1

    per_rule: dict[str, dict[str, Any]] = {}
    for (rule, split), scored in sorted(scores.items()):
        per_rule.setdefault(rule, {})[split] = {
            "fail": scored.fail.summary(),
            "fail_or_escalate": scored.fail_or_escalate.summary(),
            "turn_localisation": _round(scored.located / scored.locatable)
            if scored.locatable
            else None,
        }
    return {
        "scoring": "per (call, rule); FAIL = violation finding; FAIL+ESCALATE adds uncertain",
        "calls_scored": len(verdicts) - unlabelled,
        "calls_without_label": unlabelled,
        "rules": per_rule,
        "unevaluated_rules": [r for r in labelled_rules if r not in evaluated_rules],
        "verdicts_by_truth": {
            key: dict(sorted(c.items())) for key, c in sorted(verdict_matrix.items())
        },
        "by_family": {name: tally.summary() for name, tally in sorted(families.items())},
    }


def load_labels(path: Path) -> list[Label]:
    labels, errors = read_jsonl(path, Label)
    if errors:
        raise ValueError(f"{len(errors)} malformed label records in {path}")
    return labels
