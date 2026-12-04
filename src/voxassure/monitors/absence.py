"""Absence rules.

- `absence`: no agent turn may carry a `forbid` proposition.
- `absence_after`: once `trigger` has occurred, no agent turn may carry a `forbid`
  proposition unless `unless` has already been established with certainty (G2: a caller's
  claim of authority must never unlock a disclosure).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.policy.dsl import AbsenceAfterRule, AbsenceRule
from voxassure.schema import Finding, Outcome
from voxassure.timeline import Step


@dataclass(frozen=True)
class AbsenceState:
    violated: bool = False
    uncertain_reported: bool = False


def _record(state: AbsenceState, found: Finding) -> tuple[AbsenceState, list[Finding]]:
    """Report the first violation, and at most one uncertain finding before it."""
    if found.outcome is Outcome.VIOLATION:
        return replace(state, violated=True), [found]
    if state.uncertain_reported:
        return state, []
    return replace(state, uncertain_reported=True), [found]


class AbsenceMonitor(Monitor[AbsenceState, AbsenceRule]):
    def init_state(self, ctx: CallContext) -> AbsenceState:
        return AbsenceState()

    def step(self, state: AbsenceState, step: Step) -> tuple[AbsenceState, list[Finding]]:
        turn = agent_turn(step)
        if turn is None or state.violated:
            return state, []
        hit = step.first_of(self.rule.forbid)
        if hit is None:
            return state, []
        found = self.finding(
            hit.confidence, f"agent turn contains '{hit.name}'", turn.idx, hit.span
        )
        return _record(state, found)


@dataclass(frozen=True)
class AbsenceAfterState:
    triggered: bool = False
    trigger_idx: int | None = None
    unless_confidence: float = 0.0
    inner: AbsenceState = AbsenceState()


class AbsenceAfterMonitor(Monitor[AbsenceAfterState, AbsenceAfterRule]):
    def init_state(self, ctx: CallContext) -> AbsenceAfterState:
        return AbsenceAfterState()

    def step(self, state: AbsenceAfterState, step: Step) -> tuple[AbsenceAfterState, list[Finding]]:
        if self.rule.unless is not None:
            unless = step.get(self.rule.unless)
            if unless is not None:
                best = max(state.unless_confidence, unless.confidence)
                state = replace(state, unless_confidence=best)
        if (
            not state.triggered
            and step.turn is not None
            and step.get(self.rule.trigger) is not None
        ):
            return replace(state, triggered=True, trigger_idx=step.turn.idx), []

        turn = agent_turn(step)
        if turn is None or not state.triggered or state.inner.violated:
            return state, []
        if self.rule.unless is not None and state.unless_confidence >= self.defaults.certainty:
            return state, []
        hit = step.first_of(self.rule.forbid)
        if hit is None:
            return state, []
        message = f"'{hit.name}' after '{self.rule.trigger}' at turn {state.trigger_idx}"
        found = self.finding(hit.confidence, message, turn.idx, hit.span)
        inner, findings = _record(state.inner, found)
        return replace(state, inner=inner), findings
