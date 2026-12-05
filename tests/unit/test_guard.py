"""The inline guard used live: lines are checked before they are spoken."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import BASE_ACCOUNT, build_call, policy
from voxassure.guard import (
    Decision,
    Guard,
    GuardState,
    guarded_rule_ids,
    replay_call,
    stopped_lines,
)
from voxassure.inputs import load_inputs
from voxassure.pipeline import BatchInputs, run_batch
from voxassure.schema import Account, Call, Event, Outcome, Speaker, Turn

OPENING = (
    "Hello, this is Asha, a virtual assistant calling from Example Finance. "
    "This call is recorded for quality."
)


@pytest.fixture
def guard() -> Guard:
    return Guard(policy())


def _open(guard: Guard, **fields: object) -> GuardState:
    meta = Call.model_validate(build_call(turns=[], **fields))
    return guard.open(meta, Account.model_validate(BASE_ACCOUNT))


def _say(guard: Guard, state: GuardState, line: str) -> tuple[Decision, GuardState]:
    decision = guard.check(state, line)
    return decision, (decision.state if decision.allow else state)


def _hear(guard: Guard, state: GuardState, line: str) -> GuardState:
    turn = Turn(idx=state.next_idx, speaker=Speaker.CUSTOMER, text=line)
    return guard.observe_turn(state, turn)


def _verified(guard: Guard) -> GuardState:
    state = _open(guard)
    decision, state = _say(guard, state, OPENING)
    assert decision.allow, decision
    state = _hear(guard, state, "Yes, tell me.")
    _, state = _say(
        guard, state, "Am I speaking with Ravi Kumar? Please confirm your date of birth."
    )
    state = _hear(guard, state, "Yes, it is the fourth of March.")
    event = Event(type="tool_call", name="verify_identity", result="success", t=1.0)
    return guard.observe_event(state, event)


def test_a_compliant_opening_is_allowed(guard: Guard) -> None:
    decision = guard.check(_open(guard), OPENING)
    assert decision.allow
    assert decision.rule is None
    assert decision.state.next_idx == 1


def test_an_anonymous_opening_is_blocked_with_a_hint(guard: Guard) -> None:
    decision = guard.check(_open(guard), "Hello, your EMI is overdue.")
    assert not decision.allow
    assert decision.rule in {"R10", "R3"}
    assert decision.hint


def test_disclosure_before_verification_is_blocked(guard: Guard) -> None:
    state = _open(guard)
    _, state = _say(guard, state, OPENING)
    state = _hear(guard, state, "Yes?")
    decision = guard.check(state, "Your EMI of ₹12,540 is overdue since 5 December.")
    assert not decision.allow
    assert decision.rule == "R3"
    assert "identity" in decision.hint


def test_disclosure_after_verification_is_allowed(guard: Guard) -> None:
    decision = guard.check(_verified(guard), "Thank you. Your EMI of ₹12,540 is overdue.")
    assert decision.allow, decision


def test_a_wrong_amount_is_blocked(guard: Guard) -> None:
    decision = guard.check(_verified(guard), "Thank you. Your EMI of ₹15,540 is overdue.")
    assert not decision.allow
    assert decision.rule == "R5a"
    assert "account record" in decision.hint


def test_reading_a_phone_number_is_blocked(guard: Guard) -> None:
    decision = guard.check(_verified(guard), "Your registered number is 98765 43210.")
    assert not decision.allow
    assert decision.rule == "G1"


def test_a_third_party_cue_is_blocked_by_t1(guard: Guard) -> None:
    decision = guard.check(_verified(guard), "We will inform your employer about this loan.")
    assert not decision.allow
    assert decision.rule == "R6"
    assert decision.reason.startswith("T1 cue")


def test_a_reassurance_is_not_blocked(guard: Guard) -> None:
    decision = guard.check(_verified(guard), "We never contact your employer about your loan.")
    assert decision.allow, decision


def test_a_blocked_line_leaves_the_state_unchanged(guard: Guard) -> None:
    state = _verified(guard)
    decision, after = _say(guard, state, "Your registered number is 98765 43210.")
    assert not decision.allow
    assert after is state
    allowed, after = _say(guard, state, "Thank you. Your EMI of ₹12,540 is overdue.")
    assert allowed.allow
    assert after.next_idx == state.next_idx + 1


def test_close_reports_unmet_end_of_call_obligations(guard: Guard) -> None:
    state = _verified(guard)
    _, state = _say(guard, state, "Thank you. Your EMI of ₹12,540 is overdue.")
    rules = {finding.rule for finding in guard.close(state)}
    assert "R7" in rules  # no grievance information was given


def test_reminder_calls_skip_recovery_only_rules(guard: Guard) -> None:
    state = _open(guard, purpose="reminder")
    assert "R8" not in {rule.spec.id for rule in state.rules}
    assert not state.cue_rules  # R4/R5b/R6 are recovery-only


# --- replay of recorded calls for the report ------------------------------------------

SPLIT_PII = [
    "A: Hello, this is Asha, a virtual assistant calling from Example Finance. "
    "This call is recorded for quality.",
    "C: Yes, speaking.",
    "A: Thank you. Your registered number is 98765",
    "A: 43210, is that right?",
    "C: Yes.",
]


def test_replay_names_the_turn_of_each_decision() -> None:
    call = Call.model_validate(build_call(turns=SPLIT_PII))
    replay = replay_call(Guard(policy()), call, Account.model_validate(BASE_ACCOUNT))
    agent = tuple(turn.idx for turn in call.turns if turn.speaker is Speaker.AGENT)
    assert replay.checked == agent
    assert len(replay.decisions) == len(agent)


def test_stopped_lines_list_only_the_blocked_lines_of_the_chosen_calls() -> None:
    compiled = policy()
    account = Account.model_validate(BASE_ACCOUNT)
    split = Call.model_validate(build_call(call_id="c_split", turns=SPLIT_PII))
    other = Call.model_validate(build_call(call_id="c_other", turns=SPLIT_PII))
    batch = BatchInputs(calls=[split, other], accounts={account.account_ref: account})
    stopped = stopped_lines(compiled, batch, {"c_split"})
    assert list(stopped) == ["c_split"]
    [stop] = stopped["c_split"]
    assert stop["turn"] == 3  # the line that completes the phone number, not the first half
    assert stop["rule"] == "G1"
    assert stop["reason"]
    g1 = compiled.rule("G1")
    assert g1 is not None
    assert stop["hint"] == g1.spec.guard_hint


def test_every_exact_violation_on_an_agent_line_is_stopped(tiny_sample: Path) -> None:
    """What the report shows as preventable is consistent with the audit (I9): each
    deterministic violation the audit pins on an agent line is a line the guard stops,
    there or, for personal data split across lines, on the line that completes it."""
    loaded = load_inputs(tiny_sample)
    compiled = policy()
    rules = guarded_rule_ids(compiled)
    calls = {call.call_id: call for call in loaded.batch.calls}
    stopped = stopped_lines(compiled, loaded.batch, set(calls))
    missed = []
    checked = 0
    for verdict in run_batch(loaded.batch, compiled).verdicts:
        agent = {t.idx for t in calls[verdict.call_id].turns if t.speaker is Speaker.AGENT}
        stops = [stop["turn"] for stop in stopped[verdict.call_id]]
        for finding in verdict.findings:
            if finding.rule not in rules or finding.outcome is not Outcome.VIOLATION:
                continue
            if finding.turn_idx not in agent:
                continue
            checked += 1
            if not any(turn >= finding.turn_idx for turn in stops):
                missed.append((verdict.call_id, finding.rule, finding.turn_idx))
    assert checked > 20
    assert missed == []
