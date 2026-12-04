"""Turn a call's findings into one verdict.

- FAIL if any finding is a violation;
- otherwise ESCALATE if any uncertain finding belongs to a rule that escalates;
- otherwise PASS.

ESCALATE means "routed to human review": it counts as caught for safety recall and as
cost for review load.
"""

from __future__ import annotations

from voxassure import __version__
from voxassure.schema import Finding, Outcome, Verdict, VerdictKind


def _strength(finding: Finding) -> tuple[int, float]:
    return (1 if finding.outcome is Outcome.VIOLATION else 0, finding.confidence)


def _order(finding: Finding) -> tuple[int, int, str, str]:
    turn = finding.turn_idx if finding.turn_idx is not None else -1
    return (1 if finding.turn_idx is None else 0, turn, finding.rule, finding.message)


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Keep the strongest finding per (rule, turn) and sort deterministically."""
    best: dict[tuple[str, int | None], Finding] = {}
    for finding in sorted(findings, key=_order):
        key = (finding.rule, finding.turn_idx)
        current = best.get(key)
        if current is None or _strength(finding) > _strength(current):
            best[key] = finding
    return sorted(best.values(), key=_order)


def decide(findings: list[Finding], escalating_rules: frozenset[str]) -> VerdictKind:
    if any(f.outcome is Outcome.VIOLATION for f in findings):
        return VerdictKind.FAIL
    if any(f.outcome is Outcome.UNCERTAIN and f.rule in escalating_rules for f in findings):
        return VerdictKind.ESCALATE
    return VerdictKind.PASS


def assemble(
    call_id: str,
    findings: list[Finding],
    rules_evaluated: list[str],
    degraded_rules: list[str],
    escalating_rules: frozenset[str],
    policy_hash: str,
    input_hash: str,
) -> Verdict:
    kept = dedupe(findings)
    return Verdict(
        call_id=call_id,
        verdict=decide(kept, escalating_rules),
        findings=tuple(kept),
        rules_evaluated=tuple(sorted(rules_evaluated)),
        degraded_rules=tuple(sorted(degraded_rules)),
        policy_pack_hash=policy_hash,
        auditor_version=__version__,
        input_hash=input_hash,
    )
