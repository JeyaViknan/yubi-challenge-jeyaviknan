"""R8-style rule: after a customer `trigger`, the agent must respond with one of `response`
within N agent turns, and `then_absent` must not appear for the rest of the call."""

from __future__ import annotations

from dataclasses import dataclass, replace

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn, customer_turn
from voxassure.policy.dsl import BoundedResponseRule
from voxassure.schema import Finding
from voxassure.timeline import Step


@dataclass(frozen=True)
class BoundedResponseState:
    triggered: bool = False
    trigger_idx: int | None = None
    trigger_confidence: float = 0.0
    remaining: int = 0
    responded: bool = False
    window_failed: bool = False
    absent_violated: bool = False


class BoundedResponseMonitor(Monitor[BoundedResponseState, BoundedResponseRule]):
    def init_state(self, ctx: CallContext) -> BoundedResponseState:
        return BoundedResponseState()

    def step(
        self, state: BoundedResponseState, step: Step
    ) -> tuple[BoundedResponseState, list[Finding]]:
        customer = customer_turn(step)
        if customer is not None and not state.triggered:
            trigger = step.get(self.rule.trigger)
            if trigger is not None:
                return BoundedResponseState(
                    triggered=True,
                    trigger_idx=customer.idx,
                    trigger_confidence=trigger.confidence,
                    remaining=self.rule.within_agent_turns,
                ), []
            return state, []

        turn = agent_turn(step)
        if turn is None or not state.triggered:
            return state, []

        findings: list[Finding] = []
        if not state.responded and not state.window_failed:
            if step.first_of(self.rule.response) is not None:
                state = replace(state, responded=True)
            else:
                state = replace(state, remaining=state.remaining - 1)
                if state.remaining <= 0:
                    state = replace(state, window_failed=True)
                    message = (
                        f"no {'/'.join(self.rule.response)} within "
                        f"{self.rule.within_agent_turns} agent turn(s) after "
                        f"'{self.rule.trigger}' at turn {state.trigger_idx}"
                    )
                    confidence = state.trigger_confidence * self.turn_trust(step)
                    findings.append(self.finding(confidence, message, turn_idx=turn.idx))

        if self.rule.then_absent is not None and not state.absent_violated:
            resumed = step.get(self.rule.then_absent)
            if resumed is not None:
                state = replace(state, absent_violated=True)
                message = (
                    f"'{self.rule.then_absent}' after '{self.rule.trigger}' "
                    f"at turn {state.trigger_idx}"
                )
                confidence = min(state.trigger_confidence, resumed.confidence)
                findings.append(self.finding(confidence, message, turn.idx, resumed.span))
        return state, findings
