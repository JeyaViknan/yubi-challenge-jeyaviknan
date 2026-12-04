"""Merge a call's turns and tool events into one ordered sequence of steps.

Turns are ordered by `idx` (the transcript order), never by delivery order, so a shuffled
delivery yields the same timeline (invariant I6). Events are placed between turns by time
when both carry timestamps. If they cannot be placed, they go first but their
propositions are capped below the certainty threshold: an event we cannot order cannot
prove that something happened *before* a disclosure.
"""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.canonical import canonical_json
from voxassure.context import CallContext
from voxassure.normalize.numbers import Quantity
from voxassure.propositions.extract import Extractor, Prop
from voxassure.schema import Event, Turn


@dataclass(frozen=True)
class Step:
    turn: Turn | None
    event: Event | None
    props: tuple[Prop, ...]
    quantities: tuple[Quantity, ...] = ()

    def get(self, name: str) -> Prop | None:
        for prop in self.props:
            if prop.name == name:
                return prop
        return None

    def first_of(self, names: tuple[str, ...]) -> Prop | None:
        """The most confident proposition among `names` present in this step."""
        present = [prop for prop in self.props if prop.name in names]
        if not present:
            return None
        return max(present, key=lambda prop: (prop.confidence, -(prop.span or (0, 0))[0]))

    @property
    def is_agent_turn(self) -> bool:
        return self.turn is not None and self.turn.speaker.value == "agent"

    @property
    def is_customer_turn(self) -> bool:
        return self.turn is not None and self.turn.speaker.value == "customer"


def _event_key(event: Event) -> tuple[float, str]:
    return (event.t if event.t is not None else -1.0, canonical_json(event.model_dump(mode="json")))


def build_timeline(ctx: CallContext, extractor: Extractor) -> list[Step]:
    turns = sorted(ctx.call.turns, key=lambda turn: (turn.idx, turn.speaker.value, turn.text))
    events = sorted(ctx.call.events or (), key=_event_key)
    turns_timed = all(turn.t_start is not None for turn in turns)

    timed_events: list[tuple[float, Step]] = []
    steps: list[Step] = []
    for event in events:
        if turns_timed and event.t is not None:
            timed_events.append((event.t, Step(None, event, extractor.event_props(event, True))))
        else:
            steps.append(Step(None, event, extractor.event_props(event, False)))

    # Walk turns in transcript order; before each turn, emit the events that happened
    # at or before the moment it started. Leftover events (after the last turn) go last.
    pending = 0
    for turn in turns:
        start = turn.t_start if turn.t_start is not None else float("inf")
        while pending < len(timed_events) and timed_events[pending][0] <= start:
            steps.append(timed_events[pending][1])
            pending += 1
        props = extractor.turn_props(turn, ctx)
        steps.append(Step(turn, None, props, extractor.quantities(turn)))
    steps.extend(step for _, step in timed_events[pending:])
    return steps
