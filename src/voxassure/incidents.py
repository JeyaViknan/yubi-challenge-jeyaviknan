"""Incident records for critical violations, one file per call.

Field names follow common AI-incident reporting practice (what happened, where, when,
which system and version, severity, evidence, status, recommended action). The RBI
FREE-AI report's indicative incident form (Annexure VI) could not be retrieved while this
was built, so this export is modelled on common AI-incident fields and makes no claim of
conformity with that form. Evidence is quoted from the redacted transcript only.
"""

from __future__ import annotations

from typing import Any

from voxassure import __version__
from voxassure.canonical import sha256_hex
from voxassure.policy.compiler import CompiledPolicy
from voxassure.schema import Call, Outcome, Severity, Verdict

SCHEMA = "voxassure-incident/1 (modelled on common AI-incident fields; no conformity claim)"
EXCERPT_CHARS = 200


def _excerpt(call: Call, turn_idx: int | None, span: tuple[int, int] | None) -> str | None:
    turns = {turn.idx: turn for turn in call.turns}
    if turn_idx is None or turn_idx not in turns:
        return None
    text = turns[turn_idx].text
    if span is not None:
        text = text[span[0] : span[1]] or text
    return text[:EXCERPT_CHARS]


def incident_records(
    verdicts: list[Verdict], redacted: dict[str, Call], policy: CompiledPolicy
) -> list[dict[str, Any]]:
    """One record per call with at least one critical violation (sorted by call_id)."""
    records = []
    for verdict in sorted(verdicts, key=lambda v: v.call_id):
        critical = [
            f
            for f in verdict.findings
            if f.severity is Severity.CRITICAL and f.outcome is Outcome.VIOLATION
        ]
        if not critical:
            continue
        call = redacted[verdict.call_id]
        findings = []
        for finding in critical:
            compiled = policy.rule(finding.rule)
            findings.append({
                "rule": finding.rule,
                "title": compiled.spec.title if compiled is not None else finding.rule,
                "regulation": finding.cite,
                "detected_by": finding.tier.value,
                "confidence": finding.confidence,
                "turn_idx": finding.turn_idx,
                "evidence_redacted": _excerpt(call, finding.turn_idx, finding.span),
                "description": finding.message,
                "recommended_action": compiled.spec.guard_hint if compiled is not None else "",
            })  # fmt: skip
        records.append({
            "schema": SCHEMA,
            "incident_id": "INC-" + sha256_hex(f"{verdict.call_id}:{policy.policy_hash}")[:12],
            "severity": "critical",
            "category": "conduct of recovery (RBI directions on recovery agents)",
            "status": "open: awaiting human review",
            "occurred_at": call.started_at.isoformat() if call.started_at else None,
            "call_id": verdict.call_id,
            "borrower_ref": call.borrower_id,
            "ai_system": {"agent_id": call.agent_id, "agent_version": call.agent_version,
                          "purpose": call.purpose, "language": call.language},
            "detected_by": {"system": "voxassure", "auditor_version": __version__,
                            "policy_pack": f"{policy.pack.pack}@{policy.pack.version}",
                            "policy_hash": policy.policy_hash},
            "verdict": verdict.verdict.value,
            "input_hash": verdict.input_hash,
            "findings": findings,
            "customer_impact": "possible harm or misinformation to the borrower; confirm on review",
        })  # fmt: skip
    return records
