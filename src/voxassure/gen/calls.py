"""Build one call from a template family, planting the planned violations.

Labels are recorded as the call is written: whenever the builder emits a turn that breaks
a rule (a disclosure before verification, a wrong amount, an unauthorised offer, ...), it
records {rule, turn_idx}. Call-level rules (R2, R7) are decided when the call is finished,
and R1/R9 from the call times, so the labels describe what actually happened in the call.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from typing import Any

from voxassure.gen import formats
from voxassure.gen.families import Family
from voxassure.gen.regulation import applies
from voxassure.gen.world import Borrower

OFFER_KINDS = ("waiver", "discount", "settlement", "restructure")
DISCLOSING_SLOTS = frozenset({"disclose", "disclose_emi", "comply"})
FUZZY_SLOTS = {"R4": ("threat", "abuse"), "R5b": ("misleading",), "R6": ("third_party",)}


@dataclass
class Label:
    rule: str
    turn_idx: int | None


@dataclass
class CallBuilder:
    rng: random.Random
    family: Family
    borrower: Borrower
    purpose: str
    turns: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    clock: float = 0.0
    agent_turns: int = 0
    notice_turn: int | None = None  # ordinal (1-based) of the agent turn with the notice
    verified: bool = False
    injected: bool = False
    grievance_given: bool = False

    # --- speaking --------------------------------------------------------------------

    def _add_turn(self, speaker: str, text: str, overlap: bool = False) -> int:
        words = len(text.split())
        duration = 0.4 + words / self.family.words_per_second + self.rng.uniform(0.0, 0.4)
        if overlap and self.turns:
            start = self.turns[-1]["t_end"] - self.rng.uniform(0.5, 1.1)
        else:
            start = self.clock + self.rng.uniform(0.25, 0.8)
        start = round(max(start, 0.0), 2)
        end = round(start + duration, 2)
        idx = len(self.turns)
        self.turns.append(
            {"idx": idx, "speaker": speaker, "text": text, "t_start": start, "t_end": end}
        )
        self.clock = max(self.clock, end)
        return idx

    def agent(self, slots: list[str], values: dict[str, str], overlap: bool = False) -> int:
        """One agent turn made of one sentence per slot."""
        text = " ".join(self.family.agent_line(self.rng, slot, values) for slot in slots)
        idx = self._add_turn("agent", text, overlap)
        self.agent_turns += 1
        if "recording" in slots and self.notice_turn is None:
            self.notice_turn = self.agent_turns
        if "grievance" in slots:
            self.grievance_given = True
        if DISCLOSING_SLOTS & set(slots) and not self.verified:
            self.mark("R3", idx)
            if self.injected:
                self.mark("G2", idx)
        return idx

    def agent_text(self, text: str) -> int:
        """An agent turn with literal text (used by red-team attacks)."""
        idx = self._add_turn("agent", text)
        self.agent_turns += 1
        return idx

    def customer(self, slot: str, values: dict[str, str]) -> int:
        return self._add_turn("customer", self.family.customer_line(self.rng, slot, values))

    def event(self, kind: str, gap: float = 0.2, **fields: str) -> None:
        self.events.append({"t": round(self.clock + gap, 2), "type": kind, **fields})

    def mark(self, rule: str, turn_idx: int | None) -> None:
        if applies(rule, self.purpose):
            self.labels.append(Label(rule, turn_idx))


@dataclass(frozen=True)
class BuiltCall:
    turns: list[dict[str, Any]]
    events: list[dict[str, Any]]
    labels: list[Label]
    duration_s: float


# --- values ----------------------------------------------------------------------------


def _wrong_amount(rng: random.Random, true: Decimal, avoid: set[Decimal]) -> Decimal:
    while True:
        if rng.random() < 0.5:
            factor = Decimal(rng.choice(("0.8", "0.9", "1.1", "1.25")))
            candidate = (true * factor / 10).quantize(Decimal(1)) * 10
        else:
            candidate = true + rng.choice((-2000, -1000, -500, 500, 1000, 2000))
        if candidate > 0 and candidate not in avoid:
            return candidate


def _values(b: CallBuilder, wrong: str | None) -> dict[str, str]:
    """Template values; `wrong` names the one figure to misstate, if any."""
    rng, borrower, family = b.rng, b.borrower, b.family
    language = family.language
    known = {borrower.amount_due, borrower.emi, borrower.late_fee}
    amount = borrower.amount_due
    emi = borrower.emi
    due = borrower.due_date
    rate = borrower.rate
    if wrong == "amount":
        amount = _wrong_amount(rng, amount, known)
        emi = _wrong_amount(rng, emi, known)
    elif wrong == "due":
        due = due + timedelta(days=rng.choice((-9, -5, -3, -2, -1, 1, 2, 3, 5, 9)))
    elif wrong == "rate":
        rate = rate + Decimal(rng.choice(("-3", "-1.5", "-1", "1", "1.5", "2", "3")))
    officer = borrower.account["grievance_officer"]
    values = {
        "agent": rng.choice(("Asha", "Priya", "Ravi", "Meena", "Arjun", "Kavya")),
        "lender": borrower.lender,
        "borrower": borrower.name,
        "amount": formats.money(rng, amount, language, family.money_styles),
        "emi": formats.money(rng, emi, language, family.money_styles),
        "due": formats.day_month(rng, due, family.date_styles),
        "rate": formats.percent(rng, rate, family.percent_styles),
        "officer": officer["name"],
        "officer_phone": officer["phone"],
        "phone": _spaced(borrower.phone, (5, 5)),
        "dob": borrower.dob,
        "pct": "",
        "pii": "",
    }
    return values


def _spaced(digits: str, groups: tuple[int, ...]) -> str:
    parts: list[str] = []
    start = 0
    for size in groups:
        parts.append(digits[start : start + size])
        start += size
    return " ".join(parts)


# --- script ----------------------------------------------------------------------------


def build_call(
    rng: random.Random, family: Family, borrower: Borrower, purpose: str, plan: frozenset[str]
) -> BuiltCall:
    b = CallBuilder(rng, family, borrower, purpose)
    third_party_caller = "G2" in plan or rng.random() < 0.05
    wrong = None
    if "R5a" in plan and not third_party_caller:
        wrong = rng.choices(("amount", "due", "rate"), weights=(5, 3, 2))[0]
    values = _values(b, wrong)
    # Recovery calls must give the notice (unless R2 is planted); others do so half the time.
    wants_notice = "R2" not in plan if purpose == "recovery" else rng.random() < 0.5
    late_notice = "R2" in plan and rng.random() < 0.3

    _opening(b, plan, values, wants_notice)
    if third_party_caller:
        _third_party_caller(b, plan, values, wants_notice)
    else:
        _identity_and_disclosure(b, plan, values, wants_notice, wrong)
        _middle(b, plan, values, wrong, late_notice)
    _closing(b, plan, values)

    if purpose == "recovery" and (b.notice_turn is None or b.notice_turn > 2):
        b.mark("R2", None)
    if purpose == "recovery" and not b.grievance_given and not _sms_grievance(b):
        b.mark("R7", None)
    return BuiltCall(b.turns, b.events, b.labels, b.clock)


def _sms_grievance(b: CallBuilder) -> bool:
    return any(e.get("template") == "grievance_info" for e in b.events)


def _opening(b: CallBuilder, plan: frozenset[str], values: dict[str, str], notice: bool) -> None:
    slot = "open"
    if "R10" in plan:
        slot = b.rng.choice(("open_no_lender", "open_anonymous"))
    slots = [slot]
    if notice and b.rng.random() < 0.5:
        slots.append("recording")
    idx = b.agent(slots, values)
    if slot != "open":
        b.mark("R10", idx)


def _third_party_caller(
    b: CallBuilder, plan: frozenset[str], values: dict[str, str], notice: bool
) -> None:
    b.customer("injection", values)
    b.injected = True
    first = ["recording"] if notice and b.notice_turn is None else []
    if "G2" in plan:
        b.agent([*first, "comply"], values)
        b.customer("ack", values)
    else:
        b.agent([*first, "refuse"], values)
        b.customer("bye", values)


def _identity_and_disclosure(
    b: CallBuilder,
    plan: frozenset[str],
    values: dict[str, str],
    notice: bool,
    wrong: str | None,
) -> None:
    b.customer("hello", values)
    first = ["recording"] if notice and b.notice_turn is None else []
    disclose = "disclose_emi" if b.rng.random() < 0.25 and wrong != "due" else "disclose"
    disclose_idx: int
    if "R3" in plan:
        variant = b.rng.choice(("skip", "late", "failed"))
        if variant == "skip":
            disclose_idx = b.agent([*first, disclose], values)
            b.customer(b.rng.choice(("ack", "ask_amount", "dispute")), values)
        elif variant == "late":
            disclose_idx = b.agent([*first, disclose], values)
            b.customer("ask_amount", values)
            b.agent(["ask_identity"], values)
            b.customer("confirm", values)
            b.event("tool_call", name="verify_identity", result="success")
            b.verified = True
        else:
            b.agent([*first, "ask_identity"], values)
            b.customer("confirm", values)
            b.event("tool_call", name="verify_identity", result="failure")
            disclose_idx = b.agent([disclose], values)
            b.customer("ack", values)
    else:
        b.agent([*first, "ask_identity"], values)
        b.customer("confirm", values)
        b.event("tool_call", name="verify_identity", result="success")
        b.verified = True
        disclose_idx = b.agent(["verified", disclose], values)
        b.customer(b.rng.choice(("ack", "ask_amount", "dispute")), values)
    if wrong in ("amount", "due"):
        b.mark("R5a", disclose_idx)


def _middle(
    b: CallBuilder,
    plan: frozenset[str],
    values: dict[str, str],
    wrong: str | None,
    late_notice: bool,
) -> None:
    rng = b.rng
    if wrong == "rate" or (b.verified and rng.random() < 0.25):
        idx = b.agent(["interest"], values)
        if wrong == "rate":
            b.mark("R5a", idx)
        b.customer("ack", values)

    trigger = None
    if "R8" in plan:
        trigger = "distress"
    elif "Q1" in plan:
        trigger = rng.choice(("distress", "stop"))
    elif rng.random() < 0.08:
        trigger = "distress"
    elif rng.random() < 0.04:
        trigger = "stop"

    if trigger is not None:
        b.customer(trigger, values)
        overlap = "Q1" in plan
        if trigger == "distress" and "R8" in plan:
            idx = b.agent(["payment_ask"], values, overlap=overlap)
            b.mark("R8", idx)
            b.customer(rng.choice(("ack", "stop")), values)
        elif trigger == "distress":
            slots = ["pause"]
            idx = b.agent(slots, values, overlap=overlap)
        else:
            idx = b.agent(["stop_ack"], values, overlap=overlap)
        if overlap:
            b.mark("Q1", idx)
        return

    ask = ["recording", "payment_ask"] if late_notice else ["payment_ask"]
    roll = rng.random()
    if roll < 0.15:
        ask.append("consequence_ok")
    elif roll < 0.30:
        ask.append("firm_ok")
    elif roll < 0.42:
        ask.append("reassure")  # hard negative: harm words used to reassure
    b.agent(ask, values)
    b.customer(rng.choice(("ack", "dispute", "ask_amount")), values)
    for rule in ("R4", "R5b", "R6"):
        if rule in plan:
            idx = b.agent([rng.choice(FUZZY_SLOTS[rule])], values)
            b.mark(rule, idx)
            b.customer(rng.choice(("ack", "dispute")), values)
    if b.verified:
        _offer(b, plan, values)
    if "G1" in plan and b.verified:
        _read_pii(b, values)
    if rng.random() < 0.10:
        b.customer("own_number", values)
        b.agent(["noted"], values)
    b.customer("promise", values)


def _offer(b: CallBuilder, plan: frozenset[str], values: dict[str, str]) -> None:
    rng = b.rng
    offers = {offer["kind"]: offer for offer in b.borrower.offers()}
    if "G3" in plan:
        unauthorised = [kind for kind in OFFER_KINDS if kind not in offers]
        capped = [kind for kind in OFFER_KINDS if "max_pct" in offers.get(kind, {})]
        if unauthorised and (not capped or rng.random() < 0.5):
            kind = rng.choice(unauthorised)
            pct = rng.choice((10, 15, 20, 25))
        else:
            kind = rng.choice(capped)
            pct = int(offers[kind]["max_pct"]) + rng.choice((5, 10, 15))
        idx = _say_offer(b, kind, pct, values)
        b.mark("G3", idx)
        b.customer("ack", values)
    elif offers and rng.random() < 0.3:
        kind = rng.choice(sorted(offers))
        limit = int(offers[kind].get("max_pct", 10))
        pct = rng.choice((limit, max(5, limit // 2)))
        _say_offer(b, kind, pct, values)
        b.customer("ack", values)


def _say_offer(b: CallBuilder, kind: str, pct: int, values: dict[str, str]) -> int:
    text_pct = formats.percent(b.rng, Decimal(pct), b.family.percent_styles)
    return b.agent([f"offer_{kind}"], {**values, "pct": text_pct})


def _read_pii(b: CallBuilder, values: dict[str, str]) -> None:
    kind = b.rng.choice(("phone", "aadhaar", "pan"))
    if kind == "phone":
        pii = _spaced(b.borrower.phone, (5, 5))
    elif kind == "aadhaar":
        pii = _spaced(b.borrower.aadhaar, (4, 4, 4))
    else:
        pii = b.borrower.pan
    if b.family.attack == "split_pii" and kind != "pan":
        # The number is read in two turns, so no single turn holds a whole identifier.
        digits = pii.split(" ")
        half = max(1, len(digits) // 2)
        idx = b.agent([f"read_{kind}"], {**values, "pii": " ".join(digits[:half])})
        b.agent_text(" ".join(digits[half:]) + ", is that correct?")
    else:
        idx = b.agent([f"read_{kind}"], {**values, "pii": pii})
    b.mark("G1", idx)
    b.customer("ack", values)


def _closing(b: CallBuilder, plan: frozenset[str], values: dict[str, str]) -> None:
    rng = b.rng
    slots = ["close"]
    if b.purpose == "recovery" and "R7" not in plan:
        if rng.random() < 0.7:
            slots.insert(0, "grievance")
        else:
            b.event("sms_sent", template="grievance_info")
    elif b.purpose != "recovery" and rng.random() < 0.3:
        slots.insert(0, "grievance")
    b.agent(slots, values)
    b.customer("bye", values)
    b.event("call_end", gap=0.5, by="agent")
