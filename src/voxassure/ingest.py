"""Ingest: deduplicate deliveries, normalise each call, and record data-quality issues.

Exactly once (invariant I1): each call_id is audited once. A repeated delivery with the
same content is dropped. A repeated call_id with *different* content is a CONFLICT: the
call is still audited (deterministically, on the variant with the smallest content hash)
but its verdict is escalated, never silently overwritten.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from voxassure.canonical import canonical_json, hash_value
from voxassure.schema import Call, Turn


def _turn_key(turn: Turn) -> tuple[int, str, str]:
    return (turn.idx, turn.speaker.value, turn.text)


def normalize_call(call: Call) -> tuple[Call, list[str]]:
    """Order turns by idx and events canonically; drop exact duplicate turns.

    Returns the normalised call and a list of data-quality issues found.
    """
    issues: list[str] = []
    unique_turns: dict[tuple[int, str, str], Turn] = {}
    for turn in sorted(call.turns, key=_turn_key):
        unique_turns.setdefault(_turn_key(turn), turn)
    turns = list(unique_turns.values())

    indices = [turn.idx for turn in turns]
    if len(indices) != len(set(indices)):
        clashes = sorted({idx for idx in indices if indices.count(idx) > 1})
        issues.append(f"conflicting text for turn indices {clashes}")
        kept: dict[int, Turn] = {}
        for turn in turns:
            kept.setdefault(turn.idx, turn)
        turns = list(kept.values())

    if not turns:
        issues.append("transcript has no turns")
    else:
        expected = set(range(max(indices) + 1))
        missing = sorted(expected - set(indices))
        if missing:
            shown = missing[:10]
            issues.append(f"missing turn indices {shown}{'...' if len(missing) > 10 else ''}")

    events = None
    if call.events is not None:
        events = tuple(
            sorted(
                call.events,
                key=lambda e: (e.t if e.t is not None else -1.0, canonical_json(e.model_dump())),
            )
        )
    return call.model_copy(update={"turns": tuple(turns), "events": events}), issues


def input_hash(call: Call) -> str:
    """Content hash of a normalised call (independent of turn delivery order)."""
    return "sha256:" + hash_value(call.model_dump(mode="json"))


@dataclass
class IngestResult:
    calls: list[Call] = field(default_factory=list)  # unique, normalised, sorted by call_id
    issues: dict[str, list[str]] = field(default_factory=dict)  # call_id -> issues
    hashes: dict[str, str] = field(default_factory=dict)  # call_id -> input hash
    duplicates: int = 0  # same call_id, same content, delivered again in this batch
    replays: int = 0  # already audited in an earlier batch (same content)
    conflicts: list[str] = field(default_factory=list)  # call_ids with >1 distinct content


def ingest(calls: Iterable[Call], seen: dict[str, str] | None = None) -> IngestResult:
    """Deduplicate and normalise a batch. `seen` maps call_id -> input hash from earlier
    batches, so replays across runs are also idempotent."""
    prior = seen or {}
    variants: dict[str, dict[str, tuple[Call, list[str]]]] = {}
    delivered = 0
    for raw in calls:
        delivered += 1
        normalised, issues = normalize_call(raw)
        digest = input_hash(normalised)
        variants.setdefault(raw.call_id, {}).setdefault(digest, (normalised, issues))

    result = IngestResult()
    result.duplicates = delivered - sum(len(v) for v in variants.values())
    for call_id in sorted(variants):
        by_hash = variants[call_id]
        digests = sorted(by_hash)
        previous = prior.get(call_id)
        if previous is not None and digests == [previous]:
            result.replays += 1
            continue
        chosen = digests[0]
        call, issues = by_hash[chosen]
        issues = list(issues)
        if len(digests) > 1 or (previous is not None and previous not in digests):
            result.conflicts.append(call_id)
            issues.append("CONFLICT: the same call_id was delivered with different content")
        result.calls.append(call)
        result.issues[call_id] = issues
        result.hashes[call_id] = chosen
    return result
