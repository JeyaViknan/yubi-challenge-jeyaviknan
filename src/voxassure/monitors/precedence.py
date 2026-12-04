"""R3-style rule: `require` must be established before any `before` proposition.

Fail-closed: if the requirement is only established from transcript text (or from an event
we could not place in time), or the event stream is missing, a disclosure is UNCERTAIN
(escalated), never silently accepted.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.policy.dsl import PrecedenceRule
from voxassure.schema import Finding, Outcome
from voxassure.timeline import Step


@dataclass(frozen=True)
class PrecedenceState:
    established: float = 0.0  # best confidence that `require` has happened so far
    events_missing: bool = False
    violated: bool = False
    uncertain_reported: bool = False


class PrecedenceMonitor(Monitor[PrecedenceState, PrecedenceRule]):
    def init_state(self, ctx: CallContext) -> PrecedenceState:
        return PrecedenceState(events_missing=ctx.events_missing)

    def step(self, state: PrecedenceState, step: Step) -> tuple[PrecedenceState, list[Finding]]:
        required = step.get(self.rule.require)
        if required is not None:
            state = replace(state, established=max(state.established, required.confidence))

        turn = agent_turn(step)
        if turn is None or state.violated:
            return state, []
        disclosure = step.first_of(self.rule.before)
        if disclosure is None or state.established >= self.defaults.certainty:
            return state, []

        if state.established > 0:
            message = (
                f"'{disclosure.name}' after '{self.rule.require}' was established only "
                "from transcript text or an unordered event"
            )
            found = self.finding(
                disclosure.confidence, message, turn.idx, disclosure.span, force_uncertain=True
            )
        elif state.events_missing:
            message = f"'{disclosure.name}' with no tool events to confirm '{self.rule.require}'"
            found = self.finding(
                disclosure.confidence, message, turn.idx, disclosure.span, force_uncertain=True
            )
        else:
            message = f"'{disclosure.name}' before '{self.rule.require}'"
            found = self.finding(disclosure.confidence, message, turn.idx, disclosure.span)

        if found.outcome is Outcome.VIOLATION:
            return replace(state, violated=True), [found]
        if state.uncertain_reported:
            return state, []
        return replace(state, uncertain_reported=True), [found]
