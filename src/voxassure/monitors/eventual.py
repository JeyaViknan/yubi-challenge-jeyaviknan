"""R7-style rule: a proposition must occur at some point in the call, or be satisfied by a
matching tool event (for example an SMS carrying the grievance details)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.policy.dsl import EventualRule
from voxassure.schema import Event, Finding
from voxassure.timeline import Step


@dataclass(frozen=True)
class EventualState:
    satisfied: bool = False
    agent_turns: int = 0
    trust: float = 1.0


class EventualMonitor(Monitor[EventualState, EventualRule]):
    def init_state(self, ctx: CallContext) -> EventualState:
        return EventualState()

    def step(self, state: EventualState, step: Step) -> tuple[EventualState, list[Finding]]:
        if state.satisfied:
            return state, []
        if step.event is not None and self._event_matches(step.event):
            return replace(state, satisfied=True), []
        turn = agent_turn(step)
        if turn is None:
            return state, []
        state = replace(
            state,
            agent_turns=state.agent_turns + 1,
            trust=min(state.trust, self.turn_trust(step)),
        )
        if step.get(self.rule.require) is not None:
            return replace(state, satisfied=True), []
        return state, []

    def finish(self, state: EventualState, ctx: CallContext) -> list[Finding]:
        if state.satisfied or state.agent_turns == 0:
            return []
        if self.rule.or_event is not None and ctx.events_missing:
            message = f"'{self.rule.require}' not spoken and the event stream is missing"
            return [self.finding(state.trust, message, force_uncertain=True)]
        return [self.finding(state.trust, f"'{self.rule.require}' never provided in the call")]

    def _event_matches(self, event: Event) -> bool:
        wanted = self.rule.or_event
        if wanted is None or event.type != wanted.type:
            return False
        if wanted.template is not None and event.template != wanted.template:
            return False
        return wanted.name is None or event.name == wanted.name
