"""Inline guard latency: time every `check` while replaying recorded calls.

Each agent turn of the input calls is checked as if the voice agent were about to say it;
customer turns and tool events are observed in between (not timed). The input is replayed
in rounds until at least `min_checks` checks were timed. A short untimed warm-up first.
"""

from __future__ import annotations

import math
import time
from typing import Any

from voxassure.guard import Guard
from voxassure.pipeline import BatchInputs, account_for
from voxassure.policy.compiler import CompiledPolicy
from voxassure.schema import Speaker
from voxassure.timeline import timeline_order

WARMUP_CALLS = 200


def percentile(sorted_values: list[float], fraction: float) -> float:
    """Nearest-rank percentile of an ascending list."""
    if not sorted_values:
        raise ValueError("no values")
    rank = max(1, math.ceil(fraction * len(sorted_values)))
    return sorted_values[rank - 1]


def _replay_timed(guard: Guard, batch: BatchInputs, calls: int | None) -> tuple[list[float], int]:
    """Check durations in microseconds, and the number of blocked lines."""
    durations: list[float] = []
    blocked = 0
    for call in batch.calls[:calls]:
        account = account_for(call, batch.accounts)
        preference = batch.preferences.get(call.borrower_id or "")
        state = guard.open(call, account, preference, batch.preferences_supplied)
        for slot in timeline_order(call):
            if slot.event is not None:
                state = guard.observe_event(state, slot.event, slot.placed)
            elif slot.turn is not None and slot.turn.speaker is Speaker.AGENT:
                started = time.perf_counter_ns()
                decision = guard.check_turn(state, slot.turn)
                durations.append((time.perf_counter_ns() - started) / 1000)
                blocked += 0 if decision.allow else 1
                state = decision.state
            elif slot.turn is not None:
                state = guard.observe_turn(state, slot.turn)
    return durations, blocked


def guard_latency(policy: CompiledPolicy, batch: BatchInputs, min_checks: int) -> dict[str, Any]:
    guard = Guard(policy)
    _replay_timed(guard, batch, WARMUP_CALLS)
    durations: list[float] = []
    blocked = 0
    rounds = 0
    while len(durations) < min_checks:
        timed, blocked_now = _replay_timed(guard, batch, None)
        if not timed:
            raise ValueError("the input has no agent turns to check")
        durations.extend(timed)
        blocked += blocked_now
        rounds += 1
    ordered = sorted(durations)
    return {
        "checks": len(ordered),
        "rounds": rounds,
        "calls_per_round": len(batch.calls),
        "blocked_share": round(blocked / len(ordered), 4),
        "microseconds": {
            "p50": round(percentile(ordered, 0.50), 1),
            "p95": round(percentile(ordered, 0.95), 1),
            "p99": round(percentile(ordered, 0.99), 1),
            "max": round(ordered[-1], 1),
            "mean": round(sum(ordered) / len(ordered), 1),
        },
        "target_p99_us": 1000,
        "method": "time.perf_counter_ns around Guard.check_turn; replay of the input calls; "
        f"{WARMUP_CALLS}-call untimed warm-up; nearest-rank percentiles",
    }
