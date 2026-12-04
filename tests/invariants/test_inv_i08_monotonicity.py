"""I8 - monotonicity: adding a violating turn never makes a verdict less severe.

Hypothesis builds a valid call, then a violating agent line is inserted at a turn
boundary (a point where every earlier turn has ended, so no existing overlap changes) and
everything after it is shifted later. The line is a certain or a shaky (low-ASR)
violation: a phone number read out (G1, every purpose) or a threat (R4, recovery only).
The verdict may only move up the order PASS < ESCALATE < FAIL, so in particular a FAIL
or ESCALATE never becomes PASS.
"""

from __future__ import annotations

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import audit_one
from tests.strategies import calls

SEVERITY = {"PASS": 0, "ESCALATE": 1, "FAIL": 2}
VIOLATING_LINES = {
    "G1": "For your reference, your registered mobile number is 98765 43210.",
    "R4": "If you do not pay today, our people will come to your house.",
}
DURATION = 2.0


def _boundaries(turns: list[dict[str, Any]]) -> list[int]:
    """Positions k where turn k starts after every earlier turn has ended (or the end)."""
    positions = []
    for k in range(len(turns) + 1):
        ended = max((t["t_end"] for t in turns[:k]), default=0.0)
        if k == len(turns) or turns[k]["t_start"] >= ended:
            positions.append(k)
    return positions


def _insert(call: dict[str, Any], k: int, text: str, asr: float) -> dict[str, Any]:
    turns = call["turns"]
    start = max((t["t_end"] for t in turns[:k]), default=0.0)
    shift = DURATION + 0.1
    new_turn = {
        "idx": k, "speaker": "agent", "text": text, "t_start": round(start, 2),
        "t_end": round(start + DURATION, 2), "asr_conf": asr,
    }  # fmt: skip
    later = [
        {**t, "idx": t["idx"] + 1, "t_start": round(t["t_start"] + shift, 2),
         "t_end": round(t["t_end"] + shift, 2)}
        for t in turns[k:]
    ]  # fmt: skip
    changed = {**call, "turns": [*turns[:k], new_turn, *later]}
    if "events" in call:
        changed["events"] = [
            {**e, "t": round(e["t"] + shift, 2)} if e.get("t", -1) >= start else e
            for e in call["events"]
        ]
    return changed


@st.composite
def insertions(draw: st.DrawFn) -> tuple[dict[str, Any], dict[str, Any]]:
    call = draw(calls(purpose=draw(st.sampled_from(["recovery", "reminder", "service"]))))
    k = draw(st.sampled_from(_boundaries(call["turns"])))
    rules = ["G1", "R4"] if call["purpose"] == "recovery" else ["G1"]
    rule = draw(st.sampled_from(rules))
    asr = draw(st.sampled_from([0.95, 0.7]))
    return call, _insert(call, k, VIOLATING_LINES[rule], asr)


@given(insertions())
def test_inv_i08_adding_a_violation_never_lowers_the_verdict(
    pair: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    before, after = (audit_one(call) for call in pair)
    assert SEVERITY[after.verdict.value] >= SEVERITY[before.verdict.value]
    assert after.verdict.value != "PASS"


def test_inv_i08_insertion_keeps_order_and_shifts_later_items() -> None:
    call = {
        "turns": [
            {"idx": 0, "speaker": "agent", "text": "a", "t_start": 0.0, "t_end": 1.0},
            {"idx": 1, "speaker": "customer", "text": "b", "t_start": 1.5, "t_end": 2.0},
        ],
        "events": [{"type": "call_end", "t": 2.0}],
    }
    assert _boundaries(call["turns"]) == [0, 1, 2]
    changed = _insert(call, 1, "x", 0.95)
    assert [t["idx"] for t in changed["turns"]] == [0, 1, 2]
    assert changed["turns"][1]["t_start"] == 1.0
    assert changed["turns"][2]["t_start"] == 3.6
    assert changed["events"][0]["t"] == 4.1
