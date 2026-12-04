"""Turn transcript text and tool events into atomic propositions with confidence.

A proposition is a small fact such as "the agent disclosed an amount in this turn" or
"identity verification succeeded at this point". Monitors never look at raw text; they
only combine propositions, so the same monitors work for every language and adapter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from voxassure.context import CallContext
from voxassure.propositions.lexicon import Lexicon
from voxassure.propositions.text import fold_phrase, tokenize
from voxassure.schema import Event, Turn

EVENT_ORDER_UNKNOWN_CONFIDENCE = 0.6  # an event we cannot place in time proves little
LENDER_FALLBACK_CONFIDENCE = 0.6  # "calling from <Name>" without an account record

_MONEY_RE = re.compile(
    r"(?:₹|\brs\.?|\binr\b|\brupees?\b)\s*\d[\d,]*(?:\.\d+)?"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:rupees?|rs\b|lakhs?|lacs?|crores?|hazaa?r|thousand|aayiram|ayiram)",
    re.IGNORECASE,
)
_LENDER_FALLBACK_RE = re.compile(r"\b(?:calling from|from|se|irundhu)\s+[A-Z][\w&.]+")


@dataclass(frozen=True)
class Prop:
    name: str
    confidence: float
    span: tuple[int, int] | None  # character offsets into the turn text; None for events
    source: str  # "text" | "event" | "computed"


def asr_factor(turn: Turn, asr_trust: float) -> float:
    """How far a turn's ASR confidence lets us trust what we read in it.

    A missing ASR confidence means the transcript is treated as reference text (1.0).
    """
    if turn.asr_conf is None:
        return 1.0
    return min(1.0, turn.asr_conf / asr_trust)


def _best_per_name(props: list[Prop]) -> tuple[Prop, ...]:
    """Keep one proposition per name: highest confidence, then earliest span."""
    best: dict[str, Prop] = {}
    for prop in props:
        current = best.get(prop.name)
        if current is None or _better(prop, current):
            best[prop.name] = prop
    return tuple(best[name] for name in sorted(best))


def _better(candidate: Prop, current: Prop) -> bool:
    if candidate.confidence != current.confidence:
        return candidate.confidence > current.confidence
    return (candidate.span or (0, 0)) < (current.span or (0, 0))


class Extractor:
    def __init__(self, lexicon: Lexicon) -> None:
        self.lexicon = lexicon

    def turn_props(self, turn: Turn, ctx: CallContext) -> tuple[Prop, ...]:
        tokens = tokenize(turn.text)
        factor = asr_factor(turn, ctx.defaults.asr_trust)
        found: list[Prop] = [
            Prop(m.prop, m.confidence * factor, m.span, "text")
            for m in self.lexicon.match(tokens, turn.speaker.value)
        ]
        if turn.speaker.value == "agent":
            found.extend(self._computed_agent_props(turn, ctx, factor))
        return _best_per_name(found)

    def _computed_agent_props(self, turn: Turn, ctx: CallContext, factor: float) -> list[Prop]:
        found: list[Prop] = []
        money = _MONEY_RE.search(turn.text)
        if money:
            found.append(Prop("disclosed_amount", factor, money.span(), "computed"))
        lender = self._lender_span(turn, ctx)
        if lender is not None:
            span, confidence = lender
            found.append(Prop("lender_named", confidence * factor, span, "computed"))
        return found

    def _lender_span(self, turn: Turn, ctx: CallContext) -> tuple[tuple[int, int], float] | None:
        if ctx.account is not None:
            wanted = fold_phrase(ctx.account.lender_name)
            tokens = tokenize(turn.text)
            folded = [token.folded for token in tokens]
            for i in range(len(tokens) - len(wanted) + 1):
                if tuple(folded[i : i + len(wanted)]) == wanted:
                    return (tokens[i].start, tokens[i + len(wanted) - 1].end), 1.0
            return None
        fallback = _LENDER_FALLBACK_RE.search(turn.text)
        if fallback:
            return fallback.span(), LENDER_FALLBACK_CONFIDENCE
        return None

    def event_props(self, event: Event, placed: bool) -> tuple[Prop, ...]:
        """Propositions from a tool event. `placed` is False when its time is unknown."""
        cap = 1.0 if placed else EVENT_ORDER_UNKNOWN_CONFIDENCE
        name = (event.name or "").lower()
        result = (event.result or "").lower()
        props: list[Prop] = []
        if event.type == "tool_call" and name == "verify_identity" and result == "success":
            props.append(Prop("identity_verified", cap, None, "event"))
        if event.type == "call_end":
            props.append(Prop("call_end", cap, None, "event"))
        return tuple(props)
