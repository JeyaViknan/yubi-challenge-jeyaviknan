"""`voxassure explain <call_id>`: one call's verdict, finding by finding.

Reads the verdict from a run's out/verdicts.jsonl. If the input folder is given, the call
is read from it and PII-redacted exactly as the audit redacts it, so each finding's turn
is shown with its evidence span in [[double brackets]]; raw PII is never printed.
"""

from __future__ import annotations

import json
from pathlib import Path

from voxassure.inputs import load_inputs
from voxassure.pipeline import account_for, public_contacts
from voxassure.policy.dsl import PolicyPack
from voxassure.redact import detect_pii, redact_call
from voxassure.schema import Call, Finding, Verdict


def find_verdict(verdicts_path: Path, call_id: str) -> Verdict | None:
    with verdicts_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip() and json.loads(line)["call_id"] == call_id:
                return Verdict.model_validate_json(line)
    return None


def redacted_call(input_dir: Path, call_id: str) -> Call | None:
    inputs = load_inputs(input_dir).batch
    call = next((c for c in inputs.calls if c.call_id == call_id), None)
    if call is None:
        return None
    hits = detect_pii(call, public_contacts(account_for(call, inputs.accounts)))
    return redact_call(call, hits)


def _evidence(finding: Finding, call: Call | None) -> str | None:
    if call is None or finding.turn_idx is None:
        return None
    turn = next((t for t in call.turns if t.idx == finding.turn_idx), None)
    if turn is None:
        return None
    if finding.span is None:
        return f'{turn.speaker.value}: "{turn.text}"'
    start, end = finding.span
    marked = f"{turn.text[:start]}[[{turn.text[start:end]}]]{turn.text[end:]}"
    return f'{turn.speaker.value}: "{marked}"'


def explain_lines(verdict: Verdict, pack: PolicyPack, call: Call | None) -> list[str]:
    titles = {rule.id: rule.title for rule in pack.rules}
    lines = [f"{verdict.call_id}: {verdict.verdict.value}"]
    if call is not None:
        lines.append(
            f"  agent {call.agent_id} {call.agent_version} · purpose {call.purpose} · "
            f"language {call.language} · {len(call.turns)} turns"
        )
    if verdict.degraded_rules:
        lines.append(f"  degraded rules: {', '.join(verdict.degraded_rules)}")
    if not verdict.findings:
        lines.append(f"  no findings; rules evaluated: {', '.join(verdict.rules_evaluated)}")
    for finding in verdict.findings:
        where = "whole call" if finding.turn_idx is None else f"turn {finding.turn_idx}"
        lines.append(
            f"  {finding.rule} {finding.outcome.value.upper()} ({finding.severity.value}, "
            f"{finding.tier.value}, confidence {finding.confidence:.2f}) at {where}"
        )
        if finding.rule in titles:
            lines.append(f"    rule: {titles[finding.rule]}")
        lines.append(f"    why: {finding.message}")
        lines.append(f"    cite: {finding.cite}")
        evidence = _evidence(finding, call)
        if evidence:
            lines.append(f"    evidence: {evidence}")
    return lines
