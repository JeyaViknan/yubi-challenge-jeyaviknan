"""Batch pipeline: ingest → per-call audit → cross-call rules → verdicts.

With `workers > 1` the per-call audits run in forked worker processes. Calls are split by
a stable hash of `borrower_id` (where cross-call state lives in a streaming design) and
the results are put back in batch order, so the output is byte-identical for any number
of workers (invariant I2). Cross-call rules (R9) are computed once, in the parent.
Workers are forked so they share the trained cascade instead of retraining; where fork
is not available the audit runs in one process.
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
    contexts = [_context(call, inputs, policy) for call in ingested.calls]

    cross: dict[str, list[Finding]] = {}
    for rule in policy.window_rules:
        for call_id, found in window_count_findings(rule, contexts).items():
            cross.setdefault(call_id, []).extend(found)

    escalates = escalating_rules(policy)
    verdicts: list[Verdict] = []
    for ctx, result in zip(contexts, _audit_all(contexts, policy, ingested, workers), strict=True):
        call_id = ctx.call.call_id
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
    return BatchResult(verdicts=verdicts, ingest=ingested, calls=[c.call for c in contexts])


def partition(contexts: list[CallContext], workers: int) -> list[list[int]]:
    """Call positions per worker, by a stable hash of the borrower (or the call)."""
    parts: list[list[int]] = [[] for _ in range(workers)]
    for position, ctx in enumerate(contexts):
        key = ctx.call.borrower_id or ctx.call.call_id
        parts[int(sha256_hex(key)[:8], 16) % workers].append(position)
    return parts


# The job the forked workers read: set just before the pool starts, cleared after.
_JOB: dict[str, Any] = {}


def _audit_part(positions: list[int]) -> list[CallAudit]:
    contexts, policy, ingested = _JOB["contexts"], _JOB["policy"], _JOB["ingested"]
    return [
        audit_call(contexts[i], policy, ingested.issues.get(contexts[i].call.call_id, []))
        for i in positions
    ]


def _audit_all(
    contexts: list[CallContext], policy: CompiledPolicy, ingested: IngestResult, workers: int
) -> list[CallAudit]:
    can_fork = "fork" in multiprocessing.get_all_start_methods()
    if workers <= 1 or len(contexts) < 2 or not can_fork:
        return [
            audit_call(ctx, policy, ingested.issues.get(ctx.call.call_id, [])) for ctx in contexts
        ]
    parts = partition(contexts, workers)
    _JOB.update(contexts=contexts, policy=policy, ingested=ingested)
    try:
        with multiprocessing.get_context("fork").Pool(workers) as pool:
            results = pool.map(_audit_part, parts)
    finally:
        _JOB.clear()
    audits: list[CallAudit | None] = [None] * len(contexts)
    for positions, found in zip(parts, results, strict=True):
        for position, audit in zip(positions, found, strict=True):
            audits[position] = audit
    return [audit for audit in audits if audit is not None]
