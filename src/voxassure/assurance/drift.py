"""Drift alarms: does a newer agent version break a rule more often than the baseline?

For every agent version after the first one seen (the baseline) and every rule, compare
the share of calls with a violation finding (among calls where the rule was evaluated):

- a one-sided two-proportion z-test over the whole batch raises the alarm (z >= Z_ALARM
  with at least MIN_EVENTS violations on the new version);
- a Bernoulli CUSUM over the new version's calls in time order says how soon it would
  have fired: the detection delay, in calls and hours after the version's first call.

The findings come from the auditor, not from labels, so drift works on unlabelled data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from voxassure.assurance.stats import two_proportion_z
from voxassure.schema import Call, Outcome, Verdict

Z_ALARM = 3.0  # one-sided p ~ 0.0013 per (version, rule)
MIN_EVENTS = 5
CUSUM_RATIO = 2.0  # the CUSUM looks for a doubling of the baseline rate
CUSUM_THRESHOLD = 4.6  # about ln(100): a likelihood ratio of 100 to 1


@dataclass(frozen=True)
class _Row:
    started: datetime | None
    version: str
    violated: bool


def _rows(verdicts: list[Verdict], calls: dict[str, Call], rule: str) -> list[_Row]:
    rows = []
    for verdict in verdicts:
        if rule not in verdict.rules_evaluated:
            continue
        call = calls[verdict.call_id]
        violated = any(f.rule == rule and f.outcome is Outcome.VIOLATION for f in verdict.findings)
        rows.append(_Row(call.started_at, call.agent_version, violated))
    return rows


def _steps(baseline_rate: float) -> tuple[float, float]:
    """CUSUM increments for a violating and a clean call."""
    p0 = min(max(baseline_rate, 1e-3), 0.45)
    p1 = min(p0 * CUSUM_RATIO, 0.9)
    return math.log(p1 / p0), math.log((1 - p1) / (1 - p0))


def _in_time_order(rows: list[_Row]) -> list[_Row]:
    return sorted(rows, key=lambda row: (row.started is None, row.started))


def _cusum(rows: list[_Row], baseline_rate: float) -> dict[str, Any] | None:
    """First call (in time order) at which the CUSUM crosses the threshold."""
    up, down = _steps(baseline_rate)
    ordered = _in_time_order(rows)
    first = ordered[0].started if ordered else None
    score = 0.0
    for count, row in enumerate(ordered, start=1):
        score = max(0.0, score + (up if row.violated else down))
        if score >= CUSUM_THRESHOLD:
            hours = None
            if first is not None and row.started is not None:
                hours = round((row.started - first).total_seconds() / 3600, 1)
            return {"calls": count, "hours": hours}
    return None


def cusum_path(
    verdicts: list[Verdict], calls: dict[str, Call], rule: str, version: str, baseline_rate: float
) -> list[float]:
    """The CUSUM score after each of `version`'s calls, in time order (for the report)."""
    rows = [row for row in _rows(verdicts, calls, rule) if row.version == version]
    up, down = _steps(baseline_rate)
    path, score = [], 0.0
    for row in _in_time_order(rows):
        score = max(0.0, score + (up if row.violated else down))
        path.append(round(score, 4))
    return path


def drift_alarms(verdicts: list[Verdict], calls: dict[str, Call]) -> dict[str, Any]:
    first_seen: dict[str, datetime | None] = {}
    for verdict in verdicts:
        call = calls[verdict.call_id]
        known = first_seen.get(call.agent_version)
        if call.agent_version not in first_seen or (
            call.started_at is not None and (known is None or call.started_at < known)
        ):
            first_seen[call.agent_version] = call.started_at
    versions = sorted(first_seen, key=lambda v: (first_seen[v] is None, first_seen[v], v))
    if len(versions) < 2:
        return {"baseline": versions[0] if versions else None, "alarms": [], "checked": []}
    baseline = versions[0]
    rules = sorted({rule for verdict in verdicts for rule in verdict.rules_evaluated})
    checked = []
    for version in versions[1:]:
        for rule in rules:
            rows = _rows(verdicts, calls, rule)
            base = [row for row in rows if row.version == baseline]
            new = [row for row in rows if row.version == version]
            x0, x1 = sum(r.violated for r in base), sum(r.violated for r in new)
            z = two_proportion_z(x0, len(base), x1, len(new))
            alarm = z >= Z_ALARM and x1 >= MIN_EVENTS
            checked.append({
                "version": version, "rule": rule,
                "baseline_rate": round(x0 / len(base), 4) if base else None,
                "rate": round(x1 / len(new), 4) if new else None,
                "n_baseline": len(base), "n": len(new), "z": round(z, 2), "alarm": alarm,
                "detection": _cusum(new, x0 / len(base) if base else 0.0) if alarm else None,
            })  # fmt: skip
    return {
        "baseline": baseline,
        "method": f"one-sided two-proportion z >= {Z_ALARM} and >= {MIN_EVENTS} violations; "
        f"Bernoulli CUSUM (rate x{CUSUM_RATIO}, threshold {CUSUM_THRESHOLD}) for the delay",
        "alarms": [row for row in checked if row["alarm"]],
        "checked": checked,
    }
