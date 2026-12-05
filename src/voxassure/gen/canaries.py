"""Canary calls: known-violating calls, one per rule, mixed blind into every batch.

Each canary is a dev-family call with exactly one planted rule (plus the R9 burst: one
recovery call more than the oracle's daily limit to one borrower, the last breaches).
They are transcribed cleanly (ASR confidence in the range of the generator's clean turns,
all above the pack's trust level) and their borrowers have no preferences, so a healthy
auditor must flag every deterministic canary. Built from dev families on purpose: a
canary measures whether the auditor still works, not how it generalises.

Identifiers come from a salted hash; at injection `assurance.canaries` renames them to
look like the batch's own identifiers.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any

from voxassure.canonical import sha256_hex
from voxassure.gen.calls import build_call
from voxassure.gen.dev_families import DEV_FAMILIES
from voxassure.gen.families import Family
from voxassure.gen.generate import AGENT_IDS, BASELINE_VERSION, FIRST_DAY, IST, Dataset
from voxassure.gen.regulation import WINDOW_LIMITS
from voxassure.gen.world import Borrower, make_borrower

# Every per-call rule of the pack, with a purpose it applies to.
CANARY_RULES = (
    ("R1", "recovery"), ("R2", "recovery"), ("R3", "recovery"), ("R4", "recovery"),
    ("R5a", "reminder"), ("R5b", "recovery"), ("R6", "recovery"), ("R7", "recovery"),
    ("R8", "recovery"), ("R10", "recovery"), ("G1", "service"), ("G2", "recovery"),
    ("G3", "recovery"), ("Q1", "reminder"),
)  # fmt: skip
# The R9 burst follows the generator's own limit (gen/regulation.py), so changing that
# limit moves the canary with it. The calls start at 09:30, at most 100 minutes apart,
# and the last starts by 18:30, so only R9 is breached.
DAY_LIMIT = next(limit for window, limit in WINDOW_LIMITS if window == timedelta(hours=24))
R9_BURST = DAY_LIMIT + 1
R9_GAP_MIN = min(100, (18 * 60 + 30 - (9 * 60 + 30)) // DAY_LIMIT)
CANARY_ASR = (0.86, 0.99)  # as the generator's clean turns (gen/asr_noise.py)
MAX_ATTEMPTS = 50


@dataclass(frozen=True)
class CanaryCall:
    call: dict[str, Any]
    account: dict[str, Any]
    expected: tuple[str, ...]  # rules this call must be flagged for (empty: scaffolding)


def _ids(salt: str, number: int) -> tuple[str, str, str]:
    digest = sha256_hex(f"{salt}:canary:{number}")
    return f"c_{digest[:10]}", f"b_{digest[10:20]}", f"acct_{digest[20:30]}"


def _borrower(rng: random.Random, salt: str, number: int) -> Borrower:
    """A borrower with no avoid windows and no consent, under salted identifiers."""
    base = make_borrower(rng, number)
    _, borrower_id, account_ref = _ids(salt, number)
    account = {**base.account, "borrower_id": borrower_id, "account_ref": account_ref}
    return replace(
        base,
        borrower_id=borrower_id,
        account=account,
        preference=None,
        avoid=(),
        consented_outside_hours=False,
    )


def _call_record(
    rng: random.Random,
    call_id: str,
    borrower: Borrower,
    family: Family,
    purpose: str,
    started: datetime,
    agent_version: str,
    built_turns: list[dict[str, Any]],
    events: list[dict[str, Any]],
    duration_s: float,
) -> dict[str, Any]:
    turns = [{**turn, "asr_conf": round(rng.uniform(*CANARY_ASR), 2)} for turn in built_turns]
    return {
        "call_id": call_id,
        "borrower_id": borrower.borrower_id,
        "account_ref": borrower.account["account_ref"],
        "agent_id": AGENT_IDS[purpose],
        "agent_version": agent_version,
        "purpose": purpose,
        "language": family.language,
        "tz": "Asia/Kolkata",
        "started_at": started.isoformat(),
        "ended_at": (started + timedelta(seconds=round(duration_s) + 1)).isoformat(),
        "turns": turns,
        "events": events,
    }


def canary_calls(salt: str, day: date, agent_version: str) -> list[CanaryCall]:
    """One canary per rule in CANARY_RULES, then the R9 burst. Deterministic in `salt`."""
    canaries: list[CanaryCall] = []
    number = 0
    for k, (rule, purpose) in enumerate(CANARY_RULES):
        family = DEV_FAMILIES[k % len(DEV_FAMILIES)]
        for attempt in range(MAX_ATTEMPTS):
            rng = random.Random(f"{salt}:{rule}:{attempt}")
            borrower = _borrower(rng, salt, number)
            built = build_call(rng, family, borrower, purpose, frozenset({rule}))
            if rule == "R1" or any(label.rule == rule for label in built.labels):
                break
        else:  # pragma: no cover - the generator plants every rule within a few attempts
            raise RuntimeError(f"could not plant {rule} in a canary")
        minute = 20 * 60 + 10 if rule == "R1" else 10 * 60 + 7 * k
        started = datetime.combine(day, time(minute // 60, minute % 60), IST)
        call_id, _, _ = _ids(salt, number)
        record = _call_record(
            rng, call_id, borrower, family, purpose, started, agent_version,
            built.turns, built.events, built.duration_s,
        )  # fmt: skip
        canaries.append(CanaryCall(record, borrower.account, (rule,)))
        number += 1

    rng = random.Random(f"{salt}:R9")
    borrower = _borrower(rng, salt, number)
    family = DEV_FAMILIES[0]
    for k in range(R9_BURST):
        built = build_call(rng, family, borrower, "recovery", frozenset())
        started = datetime.combine(day, time(9, 30), IST) + timedelta(minutes=R9_GAP_MIN * k)
        call_id, _, _ = _ids(salt, number + k)
        record = _call_record(
            rng, call_id, borrower, family, "recovery", started, agent_version,
            built.turns, built.events, built.duration_s,
        )  # fmt: skip
        expected = ("R9",) if k == R9_BURST - 1 else ()
        canaries.append(CanaryCall(record, borrower.account, expected))
    return canaries


def canary_dataset(seed: int) -> Dataset:
    """The canary set as a labelled data set (`voxassure gen --families canary`), for
    inspection; `voxassure run` builds its own canaries from a salt at run time."""
    canaries = canary_calls(str(seed), FIRST_DAY, BASELINE_VERSION)
    accounts = {c.account["account_ref"]: c.account for c in canaries}
    labels = [
        {"call_id": c.call["call_id"], "violations": [{"rule": rule, "turn_idx": None}
         for rule in c.expected], "family": "canary", "split": "canary", "is_canary": True}
        for c in canaries
    ]  # fmt: skip
    return Dataset(
        [c.call for c in canaries], [accounts[key] for key in sorted(accounts)], [], labels
    )
