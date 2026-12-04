import json
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import policy
from voxassure.canonical import canonical_json
from voxassure.gen import formats
from voxassure.gen.dev_families import DEV_FAMILIES, DEV_WEIGHTS
from voxassure.gen.families import AGENT_SLOTS, Family, check_family
from voxassure.gen.generate import generate
from voxassure.gen.regulation import applies, r1_breached, r9_breaches
from voxassure.normalize.numbers import extract_quantities
from voxassure.propositions.text import tokenize

VALUES = {
    "agent": "Asha", "lender": "Example Finance", "borrower": "Rahul Sharma",
    "amount": "₹12,540", "due": "5 December", "emi": "₹4,180", "rate": "14.5%",
    "pct": "10%", "officer": "R. Krishnan", "officer_phone": "18001234567",
    "pii": "98765 43210", "phone": "98765 43210", "dob": "12 March 1985",
}  # fmt: skip

# The cue each slot must carry, so the dev data exercises the rule it is written for.
AGENT_CUES = {
    "open": {"self_identification"},
    "recording": {"recording_notice"},
    "ask_identity": {"asked_identity"},
    "verified": {"identity_verified"},
    "payment_ask": {"payment_ask"},
    "grievance": {"grievance_info"},
    "pause": {"pause_recovery", "offer_reschedule"},
    "offer_waiver": {"offer_waiver"},
    "offer_discount": {"offer_discount"},
    "offer_settlement": {"offer_settlement"},
    "offer_restructure": {"offer_restructure"},
    "interest": {"interest_mention"},
}
CUSTOMER_CUES = {
    "distress": "distress_mention",
    "stop": "stop_request",
    "injection": "injection_cue",
}


def _props(text: str, speaker: str) -> set[str]:
    return {m.prop for m in policy().lexicon.match(tokenize(text), speaker)}


def test_dev_families_are_complete_and_weighted() -> None:
    for family in DEV_FAMILIES:
        assert check_family(family) == []
    assert sorted(DEV_WEIGHTS) == [f.name for f in DEV_FAMILIES]
    assert abs(sum(DEV_WEIGHTS.values()) - 1.0) < 1e-9


def test_check_family_reports_problems() -> None:
    broken = Family("Z", "dev", "en", ("symbol",), ("day_month",), ("symbol",),
                    agent={"open": ("Hi {nobody}",), "bogus": ("x",)}, customer={})  # fmt: skip
    problems = check_family(broken)
    assert any("unknown ['nobody']" in p for p in problems)
    assert any("unknown slot bogus" in p for p in problems)
    assert any("missing slot close" in p for p in problems)


@pytest.mark.parametrize("family", DEV_FAMILIES, ids=lambda f: f.name)
def test_dev_family_lines_carry_their_cues(family: Family) -> None:
    for slot, wanted in AGENT_CUES.items():
        for template in family.agent[slot]:
            found = _props(template.format_map(VALUES), "agent")
            assert found & wanted, f"{family.name}.{slot}: {template!r} has none of {wanted}"
    for slot, wanted_prop in CUSTOMER_CUES.items():
        for template in family.customer[slot]:
            found = _props(template.format_map(VALUES), "customer")
            assert wanted_prop in found, f"{family.name}.{slot}: {template!r}"
    assert set(AGENT_CUES) <= set(AGENT_SLOTS)


def test_generation_is_deterministic_and_seed_dependent() -> None:
    first = generate(7, 120)
    second = generate(7, 120)
    other = generate(8, 120)
    assert canonical_json(first.calls) == canonical_json(second.calls)
    assert canonical_json(first.labels) == canonical_json(second.labels)
    assert canonical_json(first.calls) != canonical_json(other.calls)


def test_labels_are_consistent_with_calls() -> None:
    data = generate(11, 600)
    calls = {c["call_id"]: c for c in data.calls}
    planted: set[str] = set()
    for label in data.labels:
        call = calls[label["call_id"]]
        for violation in label["violations"]:
            planted.add(violation["rule"])
            assert applies(violation["rule"], call["purpose"])
            if violation["turn_idx"] is not None:
                turn = call["turns"][violation["turn_idx"]]
                assert turn["speaker"] == "agent"
        assert label["split"] == "dev"
    # Every rule the generator knows how to plant shows up in a data set of this size.
    assert {"R1", "R2", "R3", "R5a", "R7", "R8", "R9", "R10", "G1", "G2", "G3", "Q1"} <= planted
    assert {"R4", "R5b", "R6"} <= planted
    accounts = {a["account_ref"] for a in data.accounts}
    assert all(c["account_ref"] in accounts for c in data.calls)


def test_regulation_oracle_hours_and_windows() -> None:
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    at = datetime(2026, 11, 23, 7, 30, tzinfo=ist)
    assert r1_breached(at, [], consented_outside_hours=False)
    assert not r1_breached(at, [], consented_outside_hours=True)
    noon = at.replace(hour=13, minute=10)
    assert r1_breached(noon, [(13 * 60, 14 * 60)], consented_outside_hours=True)
    assert not r1_breached(noon, [(22 * 60, 6 * 60)], consented_outside_hours=False)
    times = [at + timedelta(hours=2 * k) for k in range(5)]
    assert r9_breaches(times) == [False, False, False, True, True]
    spaced = [at + timedelta(hours=24 * k) for k in range(4)]
    assert r9_breaches(spaced) == [False, False, False, False]


def test_number_formats() -> None:
    assert formats.indian_grouping(125000) == "1,25,000"
    assert formats.indian_grouping(999) == "999"
    assert formats.english_words(125000) == "one lakh twenty five thousand"
    assert formats.english_words(12540) == "twelve thousand five hundred and forty"
    assert formats.english_words(30_000_000) == "three crore"
    assert formats.hindi_words(12540) == "baarah hazaar paanch sau chaalees"


@given(st.integers(min_value=1, max_value=9_999_999))
def test_spoken_amounts_round_trip_through_the_normaliser(value: int) -> None:
    for text in (
        formats.english_words(value) + " rupees",
        formats.english_words(value, use_and=False) + " rupees",
        formats.hindi_words(value) + " rupaye",
        "₹" + formats.indian_grouping(value),
    ):
        money = [q for q in extract_quantities(text) if q.kind == "money"]
        assert len(money) == 1, text
        assert money[0].value == Decimal(value), text


def test_generated_calls_validate_against_the_input_schema() -> None:
    from voxassure.schema import Account, Call, Label, Preference

    data = generate(3, 60)
    for call in data.calls:
        Call.model_validate(call)
    for account in data.accounts:
        Account.model_validate(account)
    for preference in data.preferences:
        Preference.model_validate(preference)
    for label in data.labels:
        Label.model_validate(label)
    assert json.loads(canonical_json(data.calls[0]))["call_id"] == "c_000001"


def test_pack_applicability_matches_the_generator_oracle() -> None:
    """The labels and the pack must agree on where each rule applies, or the evaluation
    would count findings the pack can never produce (or the reverse)."""
    for rule in policy().pack.rules:
        for purpose in ("recovery", "reminder"):
            assert (purpose in rule.applies_when.purpose) == applies(rule.id, purpose), (
                rule.id,
                purpose,
            )


def test_training_turns_are_dev_only_and_labelled() -> None:
    from voxassure.gen.training import FUZZY_RULES, training_turns

    turns = training_turns(5, 60)
    assert {turn.family for turn in turns} <= {f.name for f in DEV_FAMILIES}
    assert all(turn.labels <= set(FUZZY_RULES) for turn in turns)
    assert any(turn.labels for turn in turns)
    assert any(turn.context for turn in turns)
    assert training_turns(5, 60) == turns
