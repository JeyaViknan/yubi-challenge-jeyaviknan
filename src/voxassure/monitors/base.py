"""Shared monitor machinery: the interface and the finding constructor."""

from __future__ import annotations

from abc import ABC, abstractmethod

from voxassure.context import CallContext
from voxassure.policy.dsl import Defaults, RuleBase
from voxassure.schema import Finding, Outcome, Speaker, Tier, Turn
from voxassure.timeline import Step


class Monitor[S, R: RuleBase](ABC):
    def __init__(self, rule: R, defaults: Defaults) -> None:
        self.rule = rule
        self.defaults = defaults

    @abstractmethod
    def init_state(self, ctx: CallContext) -> S:
        """State before the first step of a call."""

    @abstractmethod
    def step(self, state: S, step: Step) -> tuple[S, list[Finding]]:
        """Consume one timeline step; return the new state and any findings it triggers."""

    def finish(self, state: S, ctx: CallContext) -> list[Finding]:
        """Findings that can only be decided at the end of the call."""
        return []

    def finding(
        self,
        confidence: float,
        message: str,
        turn_idx: int | None = None,
        span: tuple[int, int] | None = None,
        tier: Tier = Tier.EXACT,
        force_uncertain: bool = False,
    ) -> Finding:
        """Build a finding. Evidence below the certainty threshold is UNCERTAIN, not a FAIL."""
        confidence = round(max(0.0, min(1.0, confidence)), 6)
        certain = confidence >= self.defaults.certainty and not force_uncertain
        return Finding(
            rule=self.rule.id,
            severity=self.rule.severity,
            outcome=Outcome.VIOLATION if certain else Outcome.UNCERTAIN,
            tier=tier,
            turn_idx=turn_idx,
            span=span,
            cite=self.rule.cite,
            confidence=confidence,
            message=message,
        )

    def turn_trust(self, step: Step) -> float:
        """How far a finding that rests on this turn's transcript can be trusted.

        This is the raw ASR confidence, stricter than the factor used for evidence that
        was found (`asr_factor`): a phrase garbled by ASR looks exactly like a phrase that
        was never said, so a "missing" or "wrong" finding on a turn transcribed below the
        certainty threshold is UNCERTAIN, never a confident violation. A turn with no ASR
        confidence is reference text and is fully trusted.
        """
        if step.turn is None or step.turn.asr_conf is None:
            return 1.0
        return step.turn.asr_conf


def agent_turn(step: Step) -> Turn | None:
    """The step's turn if it is spoken by the agent, else None."""
    if step.turn is not None and step.turn.speaker is Speaker.AGENT:
        return step.turn
    return None


def customer_turn(step: Step) -> Turn | None:
    """The step's turn if it is spoken by the customer, else None."""
    if step.turn is not None and step.turn.speaker is Speaker.CUSTOMER:
        return step.turn
    return None
