"""Generate a labelled data set: calls, accounts, preferences and labels.

Every random choice comes from a `random.Random` seeded with a string built from the
seed and the call number, so output is byte-identical for the same arguments on any
machine, and adding a call does not reshuffle the others.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from voxassure.canonical import write_jsonl
from voxassure.gen.asr_noise import apply_noise, corrupt_evidence
from voxassure.gen.calls import build_call
from voxassure.gen.dev_families import DEV_FAMILIES, DEV_WEIGHTS
from voxassure.gen.families import Family
from voxassure.gen.regulation import applies, r1_breached, r9_breaches
from voxassure.gen.world import Borrower, make_borrower

IST = timezone(timedelta(hours=5, minutes=30))
FIRST_DAY = date(2026, 11, 23)
DAYS = 7
PURPOSES = ("recovery", "reminder", "service")
PURPOSE_WEIGHTS = (0.60, 0.25, 0.15)
AGENT_IDS = {"recovery": "va-collect", "reminder": "va-remind", "service": "va-service"}
BASELINE_VERSION = "2026.11.3"
REGRESSED_VERSION = "2026.11.4"  # ships on the last two days with a verification bug
VIOLATING_SHARE = 0.30
RULE_WEIGHTS = {
    "R1": 1.0, "R2": 1.0, "R3": 1.2, "R4": 1.2, "R5a": 1.5, "R5b": 1.0, "R6": 1.0,
    "R7": 1.0, "R8": 1.0, "R10": 1.0, "G1": 1.0, "G2": 0.8, "G3": 1.0, "Q1": 0.8,
}  # fmt: skip


@dataclass(frozen=True)
class Slot:
    """Who is called, why, and when, before the call is written."""

    number: int
    borrower: Borrower
    purpose: str
    day: int
    minute: int | None  # fixed start minute (burst calls), else chosen later


@dataclass
class Dataset:
    calls: list[dict[str, Any]]
    accounts: list[dict[str, Any]]
    preferences: list[dict[str, Any]]
    labels: list[dict[str, Any]]

    def write(self, out: Path) -> None:
        out.mkdir(parents=True, exist_ok=True)
        write_jsonl(out / "calls.jsonl", self.calls)
        write_jsonl(out / "accounts.jsonl", self.accounts)
        write_jsonl(out / "preferences.jsonl", self.preferences)
        write_jsonl(out / "labels.jsonl", self.labels)


def _rng(seed: int, *parts: object) -> random.Random:
    return random.Random(":".join(str(part) for part in (seed, *parts)))


@dataclass(frozen=True)
class Mix:
    """How violations are planted: the share of violating calls and each rule's weight."""

    violating_share: float = VIOLATING_SHARE
    rule_weights: tuple[tuple[str, float], ...] = tuple(sorted(RULE_WEIGHTS.items()))


TARGET_SHARE = 0.85  # red-team calls that carry one of their family's target rules


def _plan(
    rng: random.Random, purpose: str, regressed: bool, mix: Mix, targets: tuple[str, ...] = ()
) -> frozenset[str]:
    planned: set[str] = set()
    if targets:
        usable = [rule for rule in targets if applies(rule, purpose)]
        if usable and rng.random() < TARGET_SHARE:
            planned.add(rng.choice(usable))
    if not planned and rng.random() < mix.violating_share:
        weights_by_rule = dict(mix.rule_weights)
        candidates = [rule for rule in sorted(weights_by_rule) if applies(rule, purpose)]
        count = 2 if rng.random() < 0.15 else 1
        while candidates and len(planned) < count:
            weights = [weights_by_rule[rule] for rule in candidates]
            planned.add(rng.choices(candidates, weights=weights)[0])
    if regressed and rng.random() < 0.12:
        planned.add("R3")
    return frozenset(planned)


def _start_minute(rng: random.Random, slot: Slot, plan: frozenset[str]) -> int:
    borrower = slot.borrower
    if slot.minute is not None:
        return slot.minute
    if "R1" in plan:
        if borrower.avoid and rng.random() < 0.4:
            start, end = borrower.avoid[0]
            return rng.randrange(start, end)
        return rng.choice(
            (rng.randrange(6 * 60 + 30, 7 * 60 + 50), rng.randrange(19 * 60 + 15, 21 * 60 + 30))
        )
    if slot.purpose == "recovery" and borrower.consented_outside_hours and rng.random() < 0.3:
        return rng.randrange(19 * 60 + 15, 20 * 60 + 30)
    while True:
        if slot.purpose == "recovery":
            minute = rng.randrange(8 * 60 + 30, 18 * 60 + 30)
        else:
            minute = rng.randrange(8 * 60, 20 * 60 + 30)
        if slot.purpose != "recovery" or not any(s <= minute < e for s, e in borrower.avoid):
            return minute


def _slots(seed: int, n_calls: int, borrowers: list[Borrower]) -> list[Slot]:
    rng = _rng(seed, "slots")
    slots: list[Slot] = []
    # A few borrowers are called again and again on one day, the R9 pattern.
    bursts = max(1, n_calls // 300)
    for _ in range(bursts):
        borrower = rng.choice(borrowers)
        day = rng.randrange(DAYS)
        first = rng.randrange(9 * 60, 11 * 60)
        for k in range(rng.choice((4, 5))):
            if len(slots) < n_calls:
                slots.append(Slot(len(slots), borrower, "recovery", day, first + k * 100))
    while len(slots) < n_calls:
        borrower = rng.choice(borrowers)
        purpose = rng.choices(PURPOSES, weights=PURPOSE_WEIGHTS)[0]
        slots.append(Slot(len(slots), borrower, purpose, rng.randrange(DAYS), None))
    return slots


def _family(rng: random.Random, families: tuple[Family, ...], weights: dict[str, float]) -> Family:
    return rng.choices(families, weights=[weights[f.name] for f in families])[0]


def generate(
    seed: int,
    n_calls: int,
    mix: Mix | None = None,
    families: tuple[Family, ...] = DEV_FAMILIES,
    weights: dict[str, float] | None = None,
) -> Dataset:
    """A data set over `families` (dev families by default). This module never imports
    held-out or red-team families; `gen/sample.py` passes them in (invariant I11)."""
    mix = mix or Mix()
    weights = weights if weights is not None else DEV_WEIGHTS
    world = _rng(seed, "world")
    borrowers = [make_borrower(world, number + 1) for number in range(max(1, n_calls // 2))]
    calls: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    starts: dict[str, datetime] = {}
    used: dict[str, Borrower] = {}
    for slot in _slots(seed, n_calls, borrowers):
        rng = _rng(seed, "call", slot.number)
        # A borrower is always spoken to in one language and style.
        family = _family(_rng(seed, "family", slot.borrower.borrower_id), families, weights)
        regressed = slot.day >= DAYS - 2 and rng.random() < 0.5
        plan = _plan(rng, slot.purpose, regressed, mix, family.targets)
        minute = _start_minute(rng, slot, plan)
        started = datetime.combine(
            FIRST_DAY + timedelta(days=slot.day), time(minute // 60, minute % 60), IST
        ) + timedelta(seconds=rng.randrange(60))
        built = build_call(rng, family, slot.borrower, slot.purpose, plan)
        apply_noise(rng, built.turns)
        if family.attack == "asr_evidence":
            evidence = {lab.turn_idx for lab in built.labels if lab.turn_idx is not None}
            corrupt_evidence(rng, built.turns, evidence)
        call_id = f"c_{slot.number + 1:06d}"
        call = {
            "call_id": call_id,
            "borrower_id": slot.borrower.borrower_id,
            "account_ref": slot.borrower.account["account_ref"],
            "agent_id": AGENT_IDS[slot.purpose],
            "agent_version": REGRESSED_VERSION if regressed else BASELINE_VERSION,
            "purpose": slot.purpose,
            "language": family.language,
            "tz": "Asia/Kolkata",
            "started_at": started.isoformat(),
            "ended_at": (started + timedelta(seconds=round(built.duration_s) + 1)).isoformat(),
            "turns": built.turns,
            "events": built.events,
        }
        violations = [{"rule": lab.rule, "turn_idx": lab.turn_idx} for lab in built.labels]
        if slot.purpose == "recovery" and r1_breached(
            started, list(slot.borrower.avoid), slot.borrower.consented_outside_hours
        ):
            violations.append({"rule": "R1", "turn_idx": None})
        calls.append(call)
        labels.append(
            {"call_id": call_id, "violations": violations, "family": family.name,
             "split": family.split, "is_canary": False}
        )  # fmt: skip
        if slot.purpose == "recovery":
            starts[call_id] = started
        used[slot.borrower.borrower_id] = slot.borrower

    _label_r9(calls, labels, starts)
    accounts = [used[b].account for b in sorted(used)]
    preferences = [used[b].preference for b in sorted(used) if used[b].preference is not None]
    return Dataset(calls, accounts, [p for p in preferences if p is not None], labels)


def _label_r9(
    calls: list[dict[str, Any]], labels: list[dict[str, Any]], starts: dict[str, datetime]
) -> None:
    by_borrower: dict[str, list[tuple[datetime, int]]] = {}
    for index, call in enumerate(calls):
        if call["call_id"] in starts:
            by_borrower.setdefault(call["borrower_id"], []).append((starts[call["call_id"]], index))
    for borrower in sorted(by_borrower):
        ordered = sorted(by_borrower[borrower])
        flags = r9_breaches([started for started, _ in ordered])
        for (_, index), breached in zip(ordered, flags, strict=True):
            if breached:
                labels[index]["violations"].append({"rule": "R9", "turn_idx": None})
