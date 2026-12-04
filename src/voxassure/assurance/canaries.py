"""Canaries: inject known-violating calls blind into a batch, then check they were caught.

The flow, run by `voxassure run` around the auditor (never inside it):

    canaries, registry = make_canaries(batch, salt)
    mixed = inject(batch, canaries, salt)          # the auditor sees one ordinary batch
    verdicts = run_batch(mixed, policy).verdicts
    business, canary = split(verdicts, registry)   # canaries leave every business count
    health = canary_report(canary, registry, policy)

The registry maps sha256(salt + call_id) to the rules each canary must be flagged for.
Canary identifiers are renamed to look like the batch's own (same prefix, same digit
count, numbered just past the batch's highest), so nothing in an identifier marks a
canary; in production the salt is a secret of the assurance team. Invariant I12: the
auditor's modules never import this one, and business outputs never contain a canary.
What blindness cannot hide: canaries are built from the dev families, so an auditor
trained to recognise those templates could learn them (see docs on the limits).
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from voxassure.canonical import sha256_hex
from voxassure.gen.canaries import canary_calls
from voxassure.gen.generate import FIRST_DAY
from voxassure.pipeline import BatchInputs
from voxassure.policy.compiler import CompiledPolicy
from voxassure.policy.dsl import FuzzyRule
from voxassure.schema import Account, Call, Verdict

DEMO_SALT = "voxassure-demo-canary-salt"  # production: a secret, e.g. $VOXASSURE_CANARY_SALT
NUMBERED_ID = re.compile(r"^(\D*)(\d+)$")


@dataclass(frozen=True)
class CanaryRegistry:
    salt: str
    expected: dict[str, tuple[str, ...]]  # sha256(salt + call_id) -> rules to be flagged

    def key(self, call_id: str) -> str:
        return sha256_hex(f"{self.salt}:{call_id}")

    def is_canary(self, call_id: str) -> bool:
        return self.key(call_id) in self.expected


def _batch_day(calls: list[Call]) -> date:
    days = sorted(call.started_at.date() for call in calls if call.started_at is not None)
    return days[0] if days else FIRST_DAY


def _batch_version(calls: list[Call]) -> str:
    """The most common agent version, so canaries look like the batch's calls."""
    counts: dict[str, int] = {}
    for call in calls:
        if call.agent_version:
            counts[call.agent_version] = counts.get(call.agent_version, 0) + 1
    if not counts:
        return "unknown"
    return sorted(counts, key=lambda version: (-counts[version], version))[0]


def _numbering(ids: set[str]) -> tuple[str, int, int] | None:
    """(prefix, digit count, highest number) if every id is one prefix plus a number of
    fixed width, like c_000123; None for any other scheme."""
    shapes = set()
    highest = -1
    for value in ids:
        match = NUMBERED_ID.match(value)
        if match is None:
            return None
        shapes.add((match[1], len(match[2])))
        highest = max(highest, int(match[2]))
    if len(shapes) != 1:
        return None
    prefix, width = shapes.pop()
    return prefix, width, highest


def lookalike_ids(originals: list[str], batch_ids: set[str], rng: random.Random) -> dict[str, str]:
    """New names for `originals` in the batch's numbering, just past its highest number,
    in a salted order. Ids are kept when the batch has no such numbering or no room."""
    numbering = _numbering(batch_ids)
    unique = sorted(set(originals))
    if numbering is None or not unique:
        return {original: original for original in unique}
    prefix, width, highest = numbering
    slots = range(highest + 1, highest + 1 + 2 * len(unique))
    if len(str(slots[-1])) > width:
        return {original: original for original in unique}
    chosen = rng.sample(slots, len(unique))
    return {original: f"{prefix}{n:0{width}d}" for original, n in zip(unique, chosen, strict=True)}


def _renamed(
    canary: dict[str, Any], account: dict[str, Any], names: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    fields = ("call_id", "borrower_id", "account_ref")
    call = {**canary, **{key: names[canary[key]] for key in fields}}
    renamed_account = {
        **account,
        "borrower_id": names[account["borrower_id"]],
        "account_ref": names[account["account_ref"]],
    }
    return call, renamed_account


def make_canaries(batch: BatchInputs, salt: str) -> tuple[BatchInputs, CanaryRegistry]:
    """The canary calls (with their accounts) for this batch, and their registry."""
    built = canary_calls(salt, _batch_day(batch.calls), _batch_version(batch.calls))
    rng = random.Random(f"{salt}:names")
    names: dict[str, str] = {}
    # Borrowers and accounts are numbered past every one the inputs know, not only the
    # batch's calls, so a canary never inherits a real borrower's preferences or account.
    borrowers = {call.borrower_id for call in batch.calls if call.borrower_id}
    borrowers |= {account.borrower_id for account in batch.accounts.values()}
    borrowers |= set(batch.preferences)
    account_refs = {call.account_ref for call in batch.calls if call.account_ref}
    account_refs |= set(batch.accounts)
    for field, batch_ids in (
        ("call_id", {call.call_id for call in batch.calls}),
        ("borrower_id", borrowers),
        ("account_ref", account_refs),
    ):
        names.update(lookalike_ids([c.call[field] for c in built], batch_ids, rng))
    taken = {call.call_id for call in batch.calls}
    calls: list[Call] = []
    accounts: dict[str, Account] = {}
    expected: dict[str, tuple[str, ...]] = {}
    registry = CanaryRegistry(salt, expected)
    for canary in built:
        record, account_record = _renamed(canary.call, canary.account, names)
        call = Call.model_validate(record)
        if call.call_id in taken:  # pragma: no cover - a 40-bit salted id collision
            raise RuntimeError(f"canary id {call.call_id} collides with the batch")
        account = Account.model_validate(account_record)
        calls.append(call)
        accounts[account.account_ref] = account
        expected[registry.key(call.call_id)] = canary.expected
    return BatchInputs(calls=calls, accounts=accounts), registry


def inject(batch: BatchInputs, canaries: BatchInputs, salt: str) -> BatchInputs:
    """The batch with the canaries placed at salted positions among its calls."""
    calls = list(batch.calls)
    rng = random.Random(f"{salt}:positions")
    for canary in canaries.calls:
        calls.insert(rng.randrange(len(calls) + 1), canary)
    return replace(batch, calls=calls, accounts={**batch.accounts, **canaries.accounts})


def split(verdicts: list[Verdict], registry: CanaryRegistry) -> tuple[list[Verdict], list[Verdict]]:
    business = [v for v in verdicts if not registry.is_canary(v.call_id)]
    canary = [v for v in verdicts if registry.is_canary(v.call_id)]
    return business, canary


def canary_report(
    verdicts: list[Verdict], registry: CanaryRegistry, policy: CompiledPolicy
) -> dict[str, Any]:
    """Which expected rules were flagged (a finding of any outcome: FAIL or ESCALATE).

    The auditor is HEALTHY when every deterministic-rule canary is caught; fuzzy-rule
    canaries are reported but do not decide health (their miss rate is bounded, not 0).
    """
    fuzzy = {rule.spec.id for rule in policy.rules if isinstance(rule.spec, FuzzyRule)}
    in_pack = {rule.spec.id for rule in policy.rules}
    by_key = {registry.key(v.call_id): v for v in verdicts}
    rows = []
    for key in sorted(registry.expected):
        verdict = by_key.get(key)
        flagged = {f.rule for f in verdict.findings} if verdict is not None else set()
        for rule in registry.expected[key]:
            if rule not in in_pack:
                continue
            rows.append({"id_hash": key, "rule": rule, "caught": rule in flagged})
    deterministic = [row for row in rows if row["rule"] not in fuzzy]
    caught_deterministic = sum(1 for row in deterministic if row["caught"])
    healthy = caught_deterministic == len(deterministic) and len(verdicts) == len(registry.expected)
    return {
        "injected": len(registry.expected),
        "audited": len(verdicts),
        "planted": len(rows),
        "caught": sum(1 for row in rows if row["caught"]),
        "deterministic_planted": len(deterministic),
        "deterministic_caught": caught_deterministic,
        "missed_rules": sorted(row["rule"] for row in rows if not row["caught"]),
        "status": "HEALTHY" if healthy else "DEGRADED",
        "rows": sorted(rows, key=lambda row: (row["rule"], row["id_hash"])),
    }
