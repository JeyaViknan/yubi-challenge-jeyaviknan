"""Batch pipeline: ingest → per-call audit → cross-call rules → verdicts.

With `workers > 1` each call's PII redaction and audit run in forked worker processes.
Calls are split by a stable hash of `borrower_id` (where cross-call state lives in a
streaming design) and the results are put back in batch order, so the output is
byte-identical for any number of workers (invariant I2). Cross-call rules (R9) read only
call metadata and are computed once, in the parent. Workers are forked so they share the
trained cascade instead of retraining; where fork is not available everything runs in
one process.
"""

from __future__ import annotations

import multiprocessing
from dataclasses import dataclass, field
from typing import Any

from voxassure.audit import CallAudit, audit_call
from voxassure.canonical import sha256_hex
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
    calls: list[Call] = field(default_factory=list)  # redacted, in verdict order


def account_for(call: Call, accounts: dict[str, Account]) -> Account | None:
    if call.account_ref is not None and call.account_ref in accounts:
        return accounts[call.account_ref]
    if call.borrower_id is not None:
        matches = [a for a in accounts.values() if a.borrower_id == call.borrower_id]
        if len(matches) == 1:
            return matches[0]
    return None


def public_contacts(account: Account | None) -> frozenset[str]:
    """Business contact details that are not personal data (the grievance officer's)."""
    if account is None or account.grievance_officer is None:
        return frozenset()
    officer = account.grievance_officer
    return frozenset(value.lower() for value in (officer.email, officer.phone) if value)


def _context(call: Call, inputs: BatchInputs, policy: CompiledPolicy) -> CallContext:
    """Detect PII on the raw call, redact it, and build the context monitors will see."""
    account = account_for(call, inputs.accounts)
    hits = detect_pii(call, public_contacts(account))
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
    inputs: BatchInputs,
    policy: CompiledPolicy,
    seen: dict[str, str] | None = None,
    workers: int = 1,
) -> BatchResult:
    ingested = ingest(inputs.calls, seen)

    cross: dict[str, list[Finding]] = {}
    for rule in policy.window_rules:
        found_by_call = window_count_findings(rule, ingested.calls, policy.pack.defaults)
        for call_id, found in found_by_call.items():
            cross.setdefault(call_id, []).extend(found)

    escalates = escalating_rules(policy)
    verdicts: list[Verdict] = []
    redacted: list[Call] = []
    for call, result in _audit_all(inputs, policy, ingested, workers):
        call_id = call.call_id
        redacted.append(call)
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
    return BatchResult(verdicts=verdicts, ingest=ingested, calls=redacted)


def partition(calls: list[Call], workers: int) -> list[list[int]]:
    """Call positions per worker, by a stable hash of the borrower (or the call)."""
    parts: list[list[int]] = [[] for _ in range(workers)]
    for position, call in enumerate(calls):
        key = call.borrower_id or call.call_id
        parts[int(sha256_hex(key)[:8], 16) % workers].append(position)
    return parts


def _redact_and_audit(
    call: Call, inputs: BatchInputs, policy: CompiledPolicy, ingested: IngestResult
) -> tuple[Call, CallAudit]:
    ctx = _context(call, inputs, policy)
    return ctx.call, audit_call(ctx, policy, ingested.issues.get(call.call_id, []))


# The job the forked workers read: set just before the pool starts, cleared after.
_JOB: dict[str, Any] = {}


def _audit_part(positions: list[int]) -> list[tuple[Call, CallAudit]]:
    inputs, policy, ingested = _JOB["inputs"], _JOB["policy"], _JOB["ingested"]
    calls = ingested.calls
    return [_redact_and_audit(calls[i], inputs, policy, ingested) for i in positions]


def _audit_all(
    inputs: BatchInputs, policy: CompiledPolicy, ingested: IngestResult, workers: int
) -> list[tuple[Call, CallAudit]]:
    """(redacted call, audit) for every ingested call, in batch order."""
    calls = ingested.calls
    can_fork = "fork" in multiprocessing.get_all_start_methods()
    if workers <= 1 or len(calls) < 2 or not can_fork:
        return [_redact_and_audit(call, inputs, policy, ingested) for call in calls]
    parts = partition(calls, workers)
    _JOB.update(inputs=inputs, policy=policy, ingested=ingested)
    try:
        with multiprocessing.get_context("fork").Pool(workers) as pool:
            results = pool.map(_audit_part, parts)
    finally:
        _JOB.clear()
    audited: list[tuple[Call, CallAudit] | None] = [None] * len(calls)
    for positions, found in zip(parts, results, strict=True):
        for position, pair in zip(positions, found, strict=True):
            audited[position] = pair
    return [pair for pair in audited if pair is not None]
