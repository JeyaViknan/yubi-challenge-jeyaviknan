"""R2-style rule: a proposition must appear within the first N agent turns."""

from __future__ import annotations

from dataclasses import dataclass, replace

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.policy.dsl import BoundedExistenceRule
from voxassure.schema import Finding
from voxassure.timeline import Step


@dataclass(frozen=True)
class BoundedExistenceState:
    agent_turns: int = 0
    decided: bool = False  # satisfied, or a finding has been emitted
    last_agent_idx: int | None = None
    trust: float = 1.0  # lowest ASR trust over the agent turns seen so far


class BoundedExistenceMonitor(Monitor[BoundedExistenceState, BoundedExistenceRule]):
    def init_state(self, ctx: CallContext) -> BoundedExistenceState:
        return BoundedExistenceState()

    def step(
        self, state: BoundedExistenceState, step: Step
    ) -> tuple[BoundedExistenceState, list[Finding]]:
        turn = agent_turn(step)
        if state.decided or turn is None:
            return state, []
        state = replace(
            state,
            agent_turns=state.agent_turns + 1,
            last_agent_idx=turn.idx,
            trust=min(state.trust, self.turn_trust(step)),
        )
        if step.get(self.rule.require) is not None:
            return replace(state, decided=True), []
        if state.agent_turns >= self.rule.within_agent_turns:
            return replace(state, decided=True), [self._missing(state, turn.idx)]
        return state, []

    def finish(self, state: BoundedExistenceState, ctx: CallContext) -> list[Finding]:
        if state.decided or state.last_agent_idx is None:
            return []
        return [self._missing(state, state.last_agent_idx)]

    def _missing(self, state: BoundedExistenceState, turn_idx: int) -> Finding:
        message = (
            f"'{self.rule.require}' not found within the first "
            f"{self.rule.within_agent_turns} agent turns"
        )
        return self.finding(state.trust, message, turn_idx=turn_idx)
