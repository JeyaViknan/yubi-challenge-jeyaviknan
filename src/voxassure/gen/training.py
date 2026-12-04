"""Turn-level training and calibration data for the fuzzy cascade, from dev families only.

The classifier never sees held-out or red-team families (invariant I11): this module
imports only the dev families, and its seeds differ from the evaluation sample's.
"""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.gen.generate import Mix, generate

FUZZY_RULES = ("R4", "R5b", "R6")
TRAIN_SEED = 101
CALIBRATION_SEED = 202
# Fuzzy violations are rare in real traffic; training plants them far more often so each
# rule has enough positive examples. Other rules stay in the mix as realistic negatives.
TRAINING_MIX = Mix(
    violating_share=0.6,
    rule_weights=(
        ("G1", 0.3), ("G3", 0.3), ("R3", 0.3), ("R4", 3.0), ("R5a", 0.3), ("R5b", 3.0),
        ("R6", 3.0), ("R8", 0.3),
    ),
)  # fmt: skip


@dataclass(frozen=True)
class TrainingTurn:
    text: str
    context: str  # the previous customer turn ("" if none)
    labels: frozenset[str]  # fuzzy rules violated in this turn
    purpose: str
    family: str
    call_id: str


def training_turns(seed: int, n_calls: int) -> list[TrainingTurn]:
    """Every agent turn of a generated dev data set, with its fuzzy-rule labels."""
    data = generate(seed, n_calls, TRAINING_MIX)
    labels_by_call = {label["call_id"]: label["violations"] for label in data.labels}
    family_by_call = {label["call_id"]: label["family"] for label in data.labels}
    turns: list[TrainingTurn] = []
    for call in data.calls:
        by_turn: dict[int, set[str]] = {}
        for violation in labels_by_call[call["call_id"]]:
            if violation["rule"] in FUZZY_RULES and violation["turn_idx"] is not None:
                by_turn.setdefault(violation["turn_idx"], set()).add(violation["rule"])
        family = family_by_call[call["call_id"]]
        context = ""
        for turn in call["turns"]:
            if turn["speaker"] == "customer":
                context = turn["text"]
                continue
            if turn["speaker"] == "agent":
                rules = frozenset(by_turn.get(turn["idx"], set()))
                turns.append(
                    TrainingTurn(
                        turn["text"], context, rules, call["purpose"], family, call["call_id"]
                    )
                )
    return turns
