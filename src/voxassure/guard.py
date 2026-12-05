"""Inline pre-speech guard: check each line the voice agent is about to say.

    guard = Guard(policy)
    state = guard.open(call_meta, account)
    state = guard.observe_turn(state, customer_turn)        # what the customer said
    state = guard.observe_event(state, tool_event)          # e.g. identity verified
    decision = guard.check(state, "Your EMI of Rs 4,180 is overdue.")
    if decision.allow:
        speak(...); state = decision.state                  # the line is now part of the call
    else:
        regenerate using decision.hint                      # keep the old state
    end_of_call_findings = guard.close(state)

The guard runs the same compiled monitors as the offline audit, on the same propositions,
so a deterministic finding the audit would attribute to an agent turn is exactly what the
guard reports for that line (invariant I9, tests/differential/). Fuzzy rules use only their
T1 lexicon cues here (no classifier): a strong cue blocks the line, everything else is
left to the offline cascade. Rules that need the whole call (R7 grievance info by the end,
R1 calling window, R9 call frequency) are reported by `close` or belong to the dialler.

PII split across consecutive turns of the same speaker ("my number is 98765" / "43210")
can only be recognised when its last piece arrives. The guard keeps the monitor states
after every step (they are immutable, so this is a list of references); when a new turn
changes the PII found in an earlier turn of the same run, it rolls back to that turn and
replays from there with the corrected propositions.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from voxassure.context import CallContext
from voxassure.pipeline import BatchInputs, account_for, public_contacts
from voxassure.policy.compiler import CompiledPolicy, CompiledRule
from voxassure.policy.dsl import FuzzyRule
from voxassure.redact import PiiHit, detect_pii_in_turns, redact_turn
from voxassure.schema import Account, Call, Event, Finding, Outcome, Preference, Speaker, Turn
from voxassure.timeline import Step, timeline_order


@dataclass(frozen=True)
class Decision:
    allow: bool
    rule: str | None  # the rule that blocked the line
    reason: str
    hint: str  # what to say instead (the rule's guard_hint)
    findings: tuple[Finding, ...]  # findings on this line, and late ones on earlier lines
    state: GuardState  # the call state if the line is spoken


@dataclass(frozen=True)
class _Point:
    """One consumed timeline step and what the monitors did with it."""

    raw_turn: Turn | None  # the turn as given (unredacted), to re-derive its PII
    event: Event | None
    placed: bool
    step: Step
    states: tuple[Any, ...]  # monitor states after this step
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class GuardState:
    ctx: CallContext  # call metadata, account, preference; `call.turns` stays empty
    rules: tuple[CompiledRule, ...]  # deterministic rules that apply to this call
    cue_rules: tuple[FuzzyRule, ...]  # fuzzy rules screened by their T1 cues
    initial: tuple[Any, ...]  # monitor states before the first step
    points: tuple[_Point, ...]
    hits: tuple[PiiHit, ...]  # PII found so far, by turn

    @property
    def states(self) -> tuple[Any, ...]:
        return self.points[-1].states if self.points else self.initial

    @property
    def next_idx(self) -> int:
        turns = [point.raw_turn.idx for point in self.points if point.raw_turn is not None]
        return max(turns) + 1 if turns else 0

    def findings(self) -> list[Finding]:
        """Every finding the monitors produced so far, in step order."""
        return [finding for point in self.points for finding in point.findings]


class Guard:
    def __init__(self, policy: CompiledPolicy) -> None:
        self.policy = policy

    # --- lifecycle ----------------------------------------------------------------------

    def open(
        self,
        call: Call,
        account: Account | None = None,
        preference: Preference | None = None,
        preferences_supplied: bool = True,
    ) -> GuardState:
        """Start a call. `call` gives the metadata; its turns are ignored, and
        `call.events is None` means no tool-event stream is connected."""
        meta = call.model_copy(update={"turns": (), "events": None if call.events is None else ()})
        ctx = CallContext(
            call=meta,
            account=account,
            preference=preference,
            defaults=self.policy.pack.defaults,
            preferences_supplied=preferences_supplied,
        )
        rules = tuple(
            rule
            for rule in self.policy.rules
            if rule.applies_to(ctx.purpose)
            and rule.monitor is not None
            and not isinstance(rule.spec, FuzzyRule)
        )
        cue_rules = tuple(
            rule.spec
            for rule in self.policy.rules
            if rule.applies_to(ctx.purpose) and isinstance(rule.spec, FuzzyRule)
        )
        initial = tuple(_monitor(rule).init_state(ctx) for rule in rules)
        return GuardState(ctx, rules, cue_rules, initial, (), ())

    def observe_turn(self, state: GuardState, turn: Turn) -> GuardState:
        """A turn that was spoken (customer turns, or agent turns not checked)."""
        new_state, _ = self._add_turn(state, turn)
        return new_state

    def observe_event(self, state: GuardState, event: Event, placed: bool = True) -> GuardState:
        """A tool event. `placed` is False if its time relative to the turns is unknown."""
        step = Step(None, event, self.policy.extractor.event_props(event, placed))
        return self._append(state, _Point(None, event, placed, step, (), ()))

    def check(self, state: GuardState, utterance: str) -> Decision:
        """Should the agent say `utterance` next?"""
        turn = Turn(idx=state.next_idx, speaker=Speaker.AGENT, text=utterance)
        return self.check_turn(state, turn)

    def check_turn(self, state: GuardState, turn: Turn) -> Decision:
        """`check` for a fully specified agent turn (replay of a recorded call)."""
        new_state, late = self._add_turn(state, turn)
        own = new_state.points[-1].findings
        found = tuple(late) + own
        blocking = [f for f in found if f.outcome is Outcome.VIOLATION]
        if blocking:
            first = blocking[0]
            return Decision(
                False, first.rule, first.message, self._hint(first.rule), found, new_state
            )
        cue = self._cue_block(new_state, new_state.points[-1].step)
        if cue is not None:
            rule, reason = cue
            return Decision(False, rule, reason, self._hint(rule), found, new_state)
        return Decision(True, None, "", "", found, new_state)

    def close(self, state: GuardState) -> list[Finding]:
        """End-of-call findings (obligations that were never met)."""
        findings: list[Finding] = []
        for rule, monitor_state in zip(state.rules, state.states, strict=True):
            findings.extend(_monitor(rule).finish(monitor_state, state.ctx))
        return findings

    # --- internals ----------------------------------------------------------------------

    def _hint(self, rule_id: str) -> str:
        compiled = self.policy.rule(rule_id)
        return compiled.spec.guard_hint if compiled is not None else ""

    def _cue_block(self, state: GuardState, step: Step) -> tuple[str, str] | None:
        """T1 screen for fuzzy rules: a certain cue in the proposed line blocks it."""
        certainty = self.policy.pack.defaults.certainty
        for rule in state.cue_rules:
            for prop in step.props:
                if prop.name in rule.cues and prop.confidence >= certainty:
                    return rule.id, f"T1 cue '{prop.name}' in the proposed line"
        return None

    def _add_turn(self, state: GuardState, turn: Turn) -> tuple[GuardState, list[Finding]]:
        """Add a turn; if it changes the PII of earlier turns in the same run, replay
        from the first changed turn. Returns the new state and late findings."""
        run = _same_speaker_run(state, turn)
        allowed = public_contacts(state.ctx.account)
        run_hits = detect_pii_in_turns([*run, turn], allowed)
        run_ids = {t.idx for t in run} | {turn.idx}
        hits = tuple(h for h in state.hits if h.turn_idx not in run_ids) + tuple(run_hits)
        changed = sorted(
            t.idx for t in run if _hits_for(state.hits, t.idx) != _hits_for(hits, t.idx)
        )
        state = replace(state, hits=hits)
        if not changed:
            return self._append(state, self._turn_point(state, turn)), []

        # Roll back to the first turn whose PII changed and replay every later step.
        first = next(
            k
            for k, point in enumerate(state.points)
            if point.raw_turn is not None and point.raw_turn.idx == changed[0]
        )
        before = {id(p): p.findings for p in state.points[first:]}
        replayed = replace(state, points=state.points[:first])
        for point in state.points[first:]:
            if point.raw_turn is not None:
                replayed = self._append(replayed, self._turn_point(replayed, point.raw_turn))
            else:
                replayed = self._append(replayed, point)
        late = [
            f
            for old, new in zip(state.points[first:], replayed.points[first:], strict=True)
            for f in new.findings
            if f not in before[id(old)]
        ]
        replayed = self._append(replayed, self._turn_point(replayed, turn))
        return replayed, late

    def _turn_point(self, state: GuardState, raw: Turn) -> _Point:
        turn = redact_turn(raw, state.hits)
        ctx = replace(state.ctx, pii=_hits_for(state.hits, raw.idx))
        extractor = self.policy.extractor
        step = Step(turn, None, extractor.turn_props(turn, ctx), extractor.quantities(turn))
        return _Point(raw, None, True, step, (), ())

    def _append(self, state: GuardState, point: _Point) -> GuardState:
        """Step every monitor over `point.step` and record the result."""
        states: list[Any] = []
        findings: list[Finding] = []
        for rule, monitor_state in zip(state.rules, state.states, strict=True):
            new_state, produced = _monitor(rule).step(monitor_state, point.step)
            states.append(new_state)
            findings.extend(produced)
        done = replace(point, states=tuple(states), findings=tuple(findings))
        return replace(state, points=(*state.points, done))


def _monitor(rule: CompiledRule) -> Any:
    assert rule.monitor is not None
    return rule.monitor


def _hits_for(hits: tuple[PiiHit, ...], turn_idx: int) -> tuple[PiiHit, ...]:
    return tuple(hit for hit in hits if hit.turn_idx == turn_idx)


def _same_speaker_run(state: GuardState, turn: Turn) -> list[Turn]:
    """The earlier turns that PII detection can join to `turn`: the consecutive turns of
    the same speaker directly before it (events in between do not break a run)."""
    run: list[Turn] = []
    expected = turn.idx - 1
    for point in reversed(state.points):
        previous = point.raw_turn
        if previous is None:
            continue
        if previous.idx != expected or previous.speaker is not turn.speaker:
            break
        run.insert(0, previous)
        expected -= 1
    return run


# --- replay of a recorded call (differential test, benchmark) -------------------------


@dataclass(frozen=True)
class Replay:
    findings: tuple[Finding, ...]  # everything the guard's monitors reported
    decisions: tuple[Decision, ...]  # one per agent turn
    checked: tuple[int, ...] = ()  # the agent turn each decision was made on


def replay_call(
    guard: Guard,
    call: Call,
    account: Account | None,
    preference: Preference | None = None,
    preferences_supplied: bool = True,
) -> Replay:
    """Feed a recorded call through the guard as if live: customer turns and events are
    observed, agent turns are checked and then spoken whatever the decision."""
    state = guard.open(call, account, preference, preferences_supplied)
    decisions: list[Decision] = []
    checked: list[int] = []
    for slot in timeline_order(call):
        if slot.event is not None:
            state = guard.observe_event(state, slot.event, slot.placed)
        elif slot.turn is not None and slot.turn.speaker is Speaker.AGENT:
            decision = guard.check_turn(state, slot.turn)
            decisions.append(decision)
            checked.append(slot.turn.idx)
            state = decision.state
        elif slot.turn is not None:
            state = guard.observe_turn(state, slot.turn)
    return Replay(tuple(state.findings() + guard.close(state)), tuple(decisions), tuple(checked))


def stopped_lines(
    policy: CompiledPolicy, batch: BatchInputs, call_ids: set[str]
) -> dict[str, list[dict[str, Any]]]:
    """For each call in `call_ids`, the recorded agent lines the guard would have stopped
    before they were spoken: turn, rule, the guard's reason and what to say instead. The
    calls must be the raw ones (the guard finds personal data itself)."""
    guard = Guard(policy)
    stopped: dict[str, list[dict[str, Any]]] = {}
    for call in batch.calls:
        if call.call_id not in call_ids:
            continue
        preference = batch.preferences.get(call.borrower_id or "")
        replay = replay_call(
            guard, call, account_for(call, batch.accounts), preference, batch.preferences_supplied
        )
        stopped[call.call_id] = [
            {"turn": turn, "rule": decision.rule, "reason": decision.reason, "hint": decision.hint}
            for turn, decision in zip(replay.checked, replay.decisions, strict=True)
            if not decision.allow
        ]
    return stopped


def guarded_rule_ids(policy: CompiledPolicy) -> frozenset[str]:
    """Rules whose findings the guard and the offline audit must agree on (I9): every
    rule with a per-call monitor except the fuzzy ones (the guard has no classifier)."""
    return frozenset(
        rule.spec.id
        for rule in policy.rules
        if rule.monitor is not None and not isinstance(rule.spec, FuzzyRule)
    )
