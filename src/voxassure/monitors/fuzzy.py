"""Fuzzy rules (R4, R5b, R6): the cascade applied turn by turn.

For each agent turn: T2 score s of the turn and the customer turn before it (T1 cues are
features of it).
- s < clear_below: no finding.
- s >= fail_at:    violation (tier T2), UNCERTAIN instead if the turn's ASR is shaky.
- otherwise:       T3 decides; the default human queue makes it UNCERTAIN (ESCALATE).
"""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.context import CallContext
from voxassure.fuzzy.cascade import Cascade, cue_scores
from voxassure.fuzzy.judges import Judge, JudgeRequest
from voxassure.monitors.base import Monitor, agent_turn, customer_turn
from voxassure.policy.dsl import Defaults, FuzzyRule
from voxassure.propositions.lexicon import Lexicon
from voxassure.schema import Finding, Tier
from voxassure.timeline import Step


@dataclass(frozen=True)
class FuzzyState:
    call_id: str
    previous_customer_text: str = ""


class FuzzyMonitor(Monitor[FuzzyState, FuzzyRule]):
    def __init__(
        self,
        rule: FuzzyRule,
        defaults: Defaults,
        cascade: Cascade,
        lexicon: Lexicon,
        judge: Judge,
    ) -> None:
        super().__init__(rule, defaults)
        self.cascade = cascade
        self.lexicon = lexicon
        self.judge = judge

    def init_state(self, ctx: CallContext) -> FuzzyState:
        return FuzzyState(ctx.call.call_id)

    def step(self, state: FuzzyState, step: Step) -> tuple[FuzzyState, list[Finding]]:
        customer = customer_turn(step)
        if customer is not None:
            return FuzzyState(state.call_id, customer.text), []
        turn = agent_turn(step)
        if turn is None:
            return state, []
        model = self.cascade.models[self.rule.id]
        cues = cue_scores(self.lexicon, turn.text, self.cascade.cue_names)
        context = state.previous_customer_text
        score = self.cascade.score(self.rule.id, turn.text, context, cues)
        if score < model.clear_below:
            return state, []
        trust = self.turn_trust(step)
        if score >= model.fail_at:
            message = f"T2 score {score:.3f} >= tau_hi {model.fail_at:.3f}"
            return state, [self.finding(trust, message, turn.idx, tier=Tier.T2)]
        request = JudgeRequest(
            self.rule.id, self.rule.title, state.call_id, turn.idx, turn.text,
            state.previous_customer_text,
        )  # fmt: skip
        judgement = self.judge.judge(request)
        band = f"T2 score {score:.3f} in [{model.clear_below:.3f}, {model.fail_at:.3f})"
        if judgement.decision == "clear":
            return state, []
        if judgement.decision == "violation":
            message = f"{band}; {self.judge.name} judge: {judgement.reason}"
            confidence = judgement.confidence * trust
            return state, [self.finding(confidence, message, turn.idx, tier=Tier.T3)]
        message = f"{band}; {judgement.reason}"
        found = self.finding(score, message, turn.idx, tier=Tier.T3, force_uncertain=True)
        return state, [found]
