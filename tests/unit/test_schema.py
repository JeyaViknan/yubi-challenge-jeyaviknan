from decimal import Decimal

import pytest
from pydantic import ValidationError

from voxassure.schema import Account, Call, Finding, Outcome, Severity, Speaker, Tier


def _call(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "call_id": "c1",
        "purpose": "Recovery ",
        "turns": [{"idx": 0, "speaker": "agent", "text": "hello", "asr_conf": 0.9}],
    }
    base.update(overrides)
    return base


def test_call_parses_and_normalises_purpose() -> None:
    call = Call.model_validate(_call())
    assert call.purpose == "recovery"
    assert call.turns[0].speaker is Speaker.AGENT
    assert call.events is None  # missing stream is distinguishable from an empty one


def test_call_ignores_unknown_fields() -> None:
    call = Call.model_validate(_call(vendor_field={"x": 1}))
    assert call.call_id == "c1"


@pytest.mark.parametrize(
    "bad",
    [
        {"call_id": ""},
        {"turns": [{"idx": -1, "speaker": "agent", "text": "x"}]},
        {"turns": [{"idx": 0, "speaker": "robot", "text": "x"}]},
        {"turns": [{"idx": 0, "speaker": "agent", "text": "x", "asr_conf": 1.5}]},
    ],
)
def test_call_rejects_invalid_fields(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Call.model_validate(_call(**bad))


def test_account_money_is_decimal() -> None:
    account = Account.model_validate(
        {
            "account_ref": "a1",
            "borrower_id": "b1",
            "amount_due_inr": "12540.00",
            "due_date": "2026-12-05",
            "lender_name": "Example Finance",
        }
    )
    assert account.amount_due_inr == Decimal("12540")
    assert isinstance(account.amount_due_inr, Decimal)


def test_finding_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        Finding.model_validate(
            {
                "rule": "R3",
                "severity": Severity.CRITICAL,
                "outcome": Outcome.VIOLATION,
                "tier": Tier.EXACT,
                "turn_idx": 2,
                "span": (0, 4),
                "cite": "x",
                "confidence": 1.0,
                "message": "m",
                "surprise": True,
            }
        )
