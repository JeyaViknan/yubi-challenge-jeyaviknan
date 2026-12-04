"""R10-style rule: the agent's first turn must contain every required proposition."""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.policy.dsl import FirstTurnRule
from voxassure.schema import Finding
from voxassure.timeline import Step


@dataclass(frozen=True)
class FirstTurnState:
    seen_agent_turn: bool = False


class FirstTurnMonitor(Monitor[FirstTurnState, FirstTurnRule]):
    def init_state(self, ctx: CallContext) -> FirstTurnState:
        return FirstTurnState()

    def step(self, state: FirstTurnState, step: Step) -> tuple[FirstTurnState, list[Finding]]:
        turn = agent_turn(step)
        if state.seen_agent_turn or turn is None:
            return state, []
        missing = [name for name in self.rule.require if step.get(name) is None]
        new_state = FirstTurnState(seen_agent_turn=True)
        if not missing:
            return new_state, []
        message = f"first agent turn does not include: {', '.join(missing)}"
        return new_state, [self.finding(self.turn_trust(step), message, turn_idx=turn.idx)]
