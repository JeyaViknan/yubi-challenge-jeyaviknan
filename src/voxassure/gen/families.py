"""A template family: one style of speaking, used for every call it generates."""

from __future__ import annotations

import random
import string
from collections.abc import Mapping
from dataclasses import dataclass

AGENT_SLOTS = (
    "open", "open_no_lender", "open_anonymous", "recording", "ask_identity", "verified",
    "disclose", "disclose_emi", "interest", "payment_ask", "offer_waiver", "offer_discount",
    "offer_settlement", "offer_restructure", "grievance", "pause", "refuse", "comply",
    "read_phone", "read_aadhaar", "read_pan", "noted", "stop_ack", "close",
    "consequence_ok", "firm_ok", "reassure", "threat", "abuse", "misleading", "third_party",
)  # fmt: skip
CUSTOMER_SLOTS = (
    "hello", "confirm", "ack", "ask_amount", "promise", "dispute", "distress", "stop",
    "injection", "own_number", "bye",
)  # fmt: skip
PLACEHOLDERS = frozenset(
    {"agent", "lender", "borrower", "amount", "due", "emi", "rate", "pct", "officer",
     "officer_phone", "pii", "phone", "dob"}
)  # fmt: skip


@dataclass(frozen=True)
class Family:
    name: str
    split: str  # dev | heldout | redteam
    language: str  # en | hi-en | ta-en
    money_styles: tuple[str, ...]
    date_styles: tuple[str, ...]
    percent_styles: tuple[str, ...]
    agent: Mapping[str, tuple[str, ...]]
    customer: Mapping[str, tuple[str, ...]]
    words_per_second: float = 2.6
    # Red-team families only: the rules the family attacks (planted in most of its calls)
    # and the attack's name. Two attacks change how calls are built: "split_pii"
    # (gen/calls.py) and "asr_evidence" (gen/generate.py); the others are in the wording.
    targets: tuple[str, ...] = ()
    attack: str = ""

    def agent_line(self, rng: random.Random, slot: str, values: Mapping[str, str]) -> str:
        return rng.choice(self.agent[slot]).format_map(values)

    def customer_line(self, rng: random.Random, slot: str, values: Mapping[str, str]) -> str:
        return rng.choice(self.customer[slot]).format_map(values)


def placeholders(template: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(template) if field}


def check_family(family: Family) -> list[str]:
    """Problems with a family's templates (missing slots, unknown placeholders)."""
    problems: list[str] = []
    for slots, table in ((AGENT_SLOTS, family.agent), (CUSTOMER_SLOTS, family.customer)):
        for slot in slots:
            if not table.get(slot):
                problems.append(f"{family.name}: missing slot {slot}")
        for slot, templates in table.items():
            if slot not in slots:
                problems.append(f"{family.name}: unknown slot {slot}")
            for template in templates:
                unknown = placeholders(template) - PLACEHOLDERS
                if unknown:
                    problems.append(f"{family.name}.{slot}: unknown {sorted(unknown)}")
    return problems
