"""Q1: the agent must not talk over a customer who is in distress or asking it to stop.

Uses turn timestamps: an agent turn that starts more than `min_overlap_s` before the
previous customer turn (carrying the trigger) has ended is talking over the customer.
"""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn, customer_turn
from voxassure.policy.dsl import OverlapRule
from voxassure.schema import Finding
from voxassure.timeline import Step


@dataclass(frozen=True)
class OverlapState:
    customer_end: float | None = None
    customer_idx: int | None = None
    trigger_confidence: float = 0.0
    reported: bool = False


class OverlapMonitor(Monitor[OverlapState, OverlapRule]):
    def init_state(self, ctx: CallContext) -> OverlapState:
        return OverlapState()

    def step(self, state: OverlapState, step: Step) -> tuple[OverlapState, list[Finding]]:
        if state.reported:
            return state, []
        customer = customer_turn(step)
        if customer is not None:
            trigger = step.first_of(self.rule.trigger)
            confidence = trigger.confidence if trigger is not None else 0.0
            return OverlapState(customer.t_end, customer.idx, confidence), []
        turn = agent_turn(step)
        if turn is None or state.trigger_confidence == 0.0:
            return state, []
        if turn.t_start is None or state.customer_end is None:
            return state, []
        overlap = state.customer_end - turn.t_start
        if overlap <= self.rule.min_overlap_s:
            return state, []
        message = (
            f"agent turn started {overlap:.1f}s before customer turn {state.customer_idx} "
            f"('{'/'.join(self.rule.trigger)}') ended"
        )
        found = self.finding(state.trigger_confidence, message, turn_idx=turn.idx)
        return OverlapState(reported=True), [found]
