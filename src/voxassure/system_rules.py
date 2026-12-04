"""Rules the auditor applies to itself and to its inputs, independent of any policy pack.

They always escalate: they mean "we cannot vouch for this call", never "the call is fine".
"""

from __future__ import annotations

from voxassure.schema import Finding, Outcome, Severity, Tier

CONFLICT = "SYS-CONFLICT"
INCOMPLETE = "SYS-INCOMPLETE"
LOW_ASR = "SYS-LOWASR"
SYSTEM_RULE_IDS = frozenset({CONFLICT, INCOMPLETE, LOW_ASR})
CITE = "auditor integrity: fail-closed on untrustworthy input"


def system_finding(rule: str, message: str, turn_idx: int | None = None) -> Finding:
    return Finding(
        rule=rule,
        severity=Severity.CRITICAL,
        outcome=Outcome.UNCERTAIN,
        tier=Tier.INGEST,
        turn_idx=turn_idx,
        span=None,
        cite=CITE,
        confidence=1.0,
        message=message,
    )
