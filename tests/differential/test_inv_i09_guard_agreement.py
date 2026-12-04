"""I9 - the inline guard and the offline audit agree on every deterministic finding.

Each call is replayed through the guard as if live (customer turns and events observed,
agent turns checked, then spoken). The guard's findings for the deterministic rules must
equal the offline audit's, finding for finding: rule, outcome, turn, span, confidence and
message, after the audit's own reporting step (`dedupe`: the strongest finding per rule
and turn). Fuzzy rules are excluded (the guard has no classifier) and so is the cross-call
R9 (the dialler's job).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import BASE_ACCOUNT, CLEAN_TURNS, build_call, policy
from voxassure.guard import Guard, guarded_rule_ids, replay_call
from voxassure.inputs import load_inputs
from voxassure.pipeline import BatchInputs, account_for, run_batch
from voxassure.schema import Account, Call, Finding, Preference, Speaker
from voxassure.verdict import dedupe


def _key(finding: Finding) -> tuple[Any, ...]:
    return (
        finding.rule, finding.outcome.value, finding.turn_idx, finding.span,
        finding.confidence, finding.message,
    )  # fmt: skip


def _agreement(batch: BatchInputs) -> list[str]:
    """Calls where guard and audit disagree, with the difference."""
    compiled = policy()
    guard = Guard(compiled)
    rules = guarded_rule_ids(compiled)
    offline = {v.call_id: v for v in run_batch(batch, compiled).verdicts}
    problems: list[str] = []
    for call in batch.calls:
        account = account_for(call, batch.accounts)
        preference = batch.preferences.get(call.borrower_id or "")
        replay = replay_call(guard, call, account, preference, batch.preferences_supplied)
        verdict = offline[call.call_id]
        audit = Counter(_key(f) for f in verdict.findings if f.rule in rules)
        live = Counter(_key(f) for f in dedupe(list(replay.findings)) if f.rule in rules)
        if audit != live:
            problems.append(f"{call.call_id}: audit-only {audit - live}, guard-only {live - audit}")
    return problems


def test_inv_i09_guard_agrees_with_audit_on_the_sample(small_sample: Path) -> None:
    loaded = load_inputs(small_sample)
    assert len(loaded.batch.calls) >= 300
    assert _agreement(loaded.batch) == []


def _batch(calls: list[dict[str, Any]], preference: dict[str, Any] | None = None) -> BatchInputs:
    prefs = {}
    if preference is not None:
        pref = Preference.model_validate(preference)
        prefs[pref.borrower_id] = pref
    account = Account.model_validate(BASE_ACCOUNT)
    return BatchInputs(
        calls=[Call.model_validate(c) for c in calls],
        accounts={account.account_ref: account},
        preferences=prefs,
        preferences_supplied=True,
    )


SPLIT_PII = [
    CLEAN_TURNS[0], CLEAN_TURNS[1], CLEAN_TURNS[2], CLEAN_TURNS[3],
    "A: Thank you. Your registered number is 98765",
    "A: 43210, is that right?",
    "C: Yes.",
    "A: For any complaint you can contact our grievance officer.",
    "C: Okay, bye.",
]  # fmt: skip


@pytest.mark.parametrize(
    "call",
    [
        build_call(),
        build_call(turns=SPLIT_PII),
        build_call(no_events=True),
        build_call(events=[{"type": "tool_call", "name": "verify_identity", "result": "success"}]),
        build_call(purpose="reminder"),
        build_call(started_at="2026-12-01T21:15:00+05:30"),
    ],
    ids=["clean", "split-pii", "no-events", "unplaced-event", "reminder", "after-hours"],
)
def test_inv_i09_guard_agrees_on_edge_cases(call: dict[str, Any]) -> None:
    assert _agreement(_batch([call])) == []


def test_inv_i09_split_pii_is_reported_late_and_blocks_the_completing_line() -> None:
    call = Call.model_validate(build_call(turns=SPLIT_PII))
    account = Account.model_validate(BASE_ACCOUNT)
    replay = replay_call(Guard(policy()), call, account)
    agent_turns = [turn.idx for turn in call.turns if turn.speaker is Speaker.AGENT]
    by_turn = dict(zip(agent_turns, replay.decisions, strict=True))
    assert by_turn[4].allow  # five digits alone are not a phone number
    completing = by_turn[5]
    assert not completing.allow
    assert completing.rule == "G1"
    assert [f.turn_idx for f in completing.findings if f.rule == "G1"] == [4]  # late finding


def test_differential_sample_is_not_trivial(small_sample: Path) -> None:
    """The sample must exercise the guard: some agent lines are blocked."""
    loaded = load_inputs(small_sample)
    guard = Guard(policy())
    blocked = Counter()
    for call in loaded.batch.calls[:200]:
        account = account_for(call, loaded.batch.accounts)
        for decision in replay_call(guard, call, account).decisions:
            if not decision.allow:
                blocked[decision.rule] += 1
    assert {"R3", "G1", "R5a"} <= set(blocked), json.dumps(blocked)


@pytest.mark.slow
def test_inv_i09_guard_agrees_with_audit_on_the_full_sample() -> None:
    from tests.helpers import ROOT

    assert _agreement(load_inputs(ROOT / "data" / "sample").batch) == []
