"""Audit one call: run every applicable compiled monitor over its timeline."""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.context import CallContext
from voxassure.policy.compiler import CompiledPolicy
from voxassure.schema import Finding, Speaker
from voxassure.system_rules import CONFLICT, INCOMPLETE, LOW_ASR, system_finding
from voxassure.timeline import build_timeline


@dataclass(frozen=True)
class CallAudit:
    call_id: str
    findings: tuple[Finding, ...]
    rules_evaluated: tuple[str, ...]
    degraded_rules: tuple[str, ...]


def _system_findings(ctx: CallContext, issues: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for issue in issues:
        rule = CONFLICT if issue.startswith("CONFLICT") else INCOMPLETE
        findings.append(system_finding(rule, issue))
    floor = ctx.defaults.asr_floor
    for turn in ctx.call.turns:
        if turn.speaker is Speaker.AGENT and turn.asr_conf is not None and turn.asr_conf < floor:
            message = f"agent turn transcribed at ASR confidence {turn.asr_conf:.2f} < {floor}"
            findings.append(system_finding(LOW_ASR, message, turn.idx))
    return findings


def audit_call(ctx: CallContext, policy: CompiledPolicy, issues: list[str]) -> CallAudit:
    applicable = [rule for rule in policy.rules if rule.applies_to(ctx.purpose)]
    monitors = [rule.monitor for rule in applicable if rule.monitor is not None]
    states = [monitor.init_state(ctx) for monitor in monitors]

    findings: list[Finding] = []
    for step in build_timeline(ctx, policy.extractor):
        for i, monitor in enumerate(monitors):
            states[i], produced = monitor.step(states[i], step)
            findings.extend(produced)
    for monitor, state in zip(monitors, states, strict=True):
        findings.extend(monitor.finish(state, ctx))
    findings.extend(_system_findings(ctx, issues))

    return CallAudit(
        call_id=ctx.call.call_id,
        findings=tuple(findings),
        rules_evaluated=tuple(sorted(rule.spec.id for rule in applicable)),
        degraded_rules=tuple(sorted(rule.spec.id for rule in applicable if rule.degraded(ctx))),
    )
