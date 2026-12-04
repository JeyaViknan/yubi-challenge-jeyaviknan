"""Batch pipeline: ingest → per-call audit → cross-call rules → verdicts."""

from __future__ import annotations

from dataclasses import dataclass, field

from voxassure.audit import audit_call
from voxassure.context import CallContext
from voxassure.crosscall import window_count_findings
from voxassure.ingest import IngestResult, ingest
from voxassure.policy.compiler import CompiledPolicy
from voxassure.redact import detect_pii, redact_call
from voxassure.schema import Account, Call, Finding, Preference, Verdict
from voxassure.system_rules import SYSTEM_RULE_IDS
from voxassure.verdict import assemble


@dataclass(frozen=True)
class BatchInputs:
    calls: list[Call]
    accounts: dict[str, Account] = field(default_factory=dict)  # by account_ref
    preferences: dict[str, Preference] = field(default_factory=dict)  # by borrower_id
    preferences_supplied: bool = False


@dataclass(frozen=True)
class BatchResult:
    verdicts: list[Verdict]
    ingest: IngestResult


def _account_for(call: Call, accounts: dict[str, Account]) -> Account | None:
    if call.account_ref is not None and call.account_ref in accounts:
        return accounts[call.account_ref]
    if call.borrower_id is not None:
        matches = [a for a in accounts.values() if a.borrower_id == call.borrower_id]
        if len(matches) == 1:
            return matches[0]
    return None


def _public_contacts(account: Account | None) -> frozenset[str]:
    """Business contact details that are not personal data (the grievance officer's)."""
    if account is None or account.grievance_officer is None:
        return frozenset()
    officer = account.grievance_officer
    return frozenset(value.lower() for value in (officer.email, officer.phone) if value)


def _context(call: Call, inputs: BatchInputs, policy: CompiledPolicy) -> CallContext:
    """Detect PII on the raw call, redact it, and build the context monitors will see."""
    account = _account_for(call, inputs.accounts)
    hits = detect_pii(call, _public_contacts(account))
    return CallContext(
        call=redact_call(call, hits),
        account=account,
        preference=inputs.preferences.get(call.borrower_id or ""),
        defaults=policy.pack.defaults,
        preferences_supplied=inputs.preferences_supplied,
        pii=tuple(hits),
    )


def escalating_rules(policy: CompiledPolicy) -> frozenset[str]:
    from_pack = {rule.spec.id for rule in policy.rules if rule.spec.on_uncertain == "escalate"}
    return frozenset(from_pack) | SYSTEM_RULE_IDS


def run_batch(
    inputs: BatchInputs, policy: CompiledPolicy, seen: dict[str, str] | None = None
) -> BatchResult:
    ingested = ingest(inputs.calls, seen)
    contexts = [_context(call, inputs, policy) for call in ingested.calls]

    cross: dict[str, list[Finding]] = {}
    for rule in policy.window_rules:
        for call_id, found in window_count_findings(rule, contexts).items():
            cross.setdefault(call_id, []).extend(found)

    escalates = escalating_rules(policy)
    verdicts: list[Verdict] = []
    for ctx in contexts:
        call_id = ctx.call.call_id
        result = audit_call(ctx, policy, ingested.issues.get(call_id, []))
        verdicts.append(
            assemble(
                call_id=call_id,
                findings=list(result.findings) + cross.get(call_id, []),
                rules_evaluated=list(result.rules_evaluated),
                degraded_rules=list(result.degraded_rules),
                escalating_rules=escalates,
                policy_hash=policy.policy_hash,
                input_hash=ingested.hashes[call_id],
            )
        )
    return BatchResult(verdicts=verdicts, ingest=ingested)
