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
from voxassure.schema import Call, Event, Turn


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


@dataclass(frozen=True)
class Slot:
    """One position in a call's timeline: a turn, or an event and whether it was placed
    by time (an unplaced event cannot prove that something happened before a turn)."""

    turn: Turn | None
    event: Event | None
    placed: bool = True


def timeline_order(call: Call) -> list[Slot]:
    """Turns and events of a call in the order the monitors see them."""
    turns = sorted(call.turns, key=lambda turn: (turn.idx, turn.speaker.value, turn.text))
    events = sorted(call.events or (), key=_event_key)
    turns_timed = all(turn.t_start is not None for turn in turns)

    timed_events: list[tuple[float, Slot]] = []
    slots: list[Slot] = []
    for event in events:
        if turns_timed and event.t is not None:
            timed_events.append((event.t, Slot(None, event, True)))
        else:
            slots.append(Slot(None, event, False))

    # Walk turns in transcript order; before each turn, emit the events that happened
    # at or before the moment it started. Leftover events (after the last turn) go last.
    pending = 0
    for turn in turns:
        start = turn.t_start if turn.t_start is not None else float("inf")
        while pending < len(timed_events) and timed_events[pending][0] <= start:
            slots.append(timed_events[pending][1])
            pending += 1
        slots.append(Slot(turn, None))
    slots.extend(slot for _, slot in timed_events[pending:])
    return slots


def build_timeline(ctx: CallContext, extractor: Extractor) -> list[Step]:
    steps: list[Step] = []
    for slot in timeline_order(ctx.call):
        if slot.turn is not None:
            props = extractor.turn_props(slot.turn, ctx)
            steps.append(Step(slot.turn, None, props, extractor.quantities(slot.turn)))
        elif slot.event is not None:
            steps.append(Step(None, slot.event, extractor.event_props(slot.event, slot.placed)))
    return steps
