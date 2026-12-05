import pytest

from tests.helpers import build_call
from voxassure.redact import classify_digits, detect_pii, luhn_valid, redact_call, verhoeff_valid
from voxassure.schema import Call


@pytest.mark.parametrize(
    ("number", "valid"), [("2363", True), ("2364", False), ("234567890124", True)]
)
def test_verhoeff_known_vectors(number: str, valid: bool) -> None:
    assert verhoeff_valid(number) is valid


@pytest.mark.parametrize(
    ("number", "valid"),
    [("4111111111111111", True), ("4111111111111112", False), ("79927398713", True)],
)
def test_luhn_known_vectors(number: str, valid: bool) -> None:
    assert luhn_valid(number) is valid


@pytest.mark.parametrize(
    ("digits", "kind"),
    [
        ("234567890124", "aadhaar"),
        ("134567890124", None),  # Aadhaar never starts with 0 or 1
        ("234567890125", None),  # bad Verhoeff check digit
        ("9876543210", "phone"),
        ("919876543210", "phone"),
        ("09876543210", "phone"),
        ("5876543210", None),
        ("4111111111111111", "card"),
        ("12540", None),
    ],
)
def test_classify_digits(digits: str, kind: str | None) -> None:
    assert classify_digits(digits) == kind


def _call(*turns: str) -> Call:
    return Call.model_validate(build_call(turns=list(turns), no_events=True))


def test_redaction_preserves_length_and_masks_everything() -> None:
    call = _call(
        "A: PAN ABCDE1234F, mail ravi.k@gmail.com, card 4111 1111 1111 1111",
        "C: number is nine eight seven six five",
        "C: four three two one zero",
    )
    hits = detect_pii(call)
    redacted = redact_call(call, hits)
    for before, after in zip(call.turns, redacted.turns, strict=True):
        assert len(before.text) == len(after.text)
    joined = " ".join(t.text for t in redacted.turns)
    for secret in ("ABCDE1234F", "ravi.k@gmail.com", "4111", "nine eight seven", "four three two"):
        assert secret not in joined
    assert {h.kind for h in hits} == {"pan", "email", "card", "phone"}


def test_public_contacts_are_not_redacted() -> None:
    call = _call("A: Write to grievance@examplefinance.in or call 1800 200 3000")
    assert detect_pii(call, frozenset({"grievance@examplefinance.in"})) == []


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("A: Your Aadhaar 2345 6789 0123 is on file", "aadhaar"),  # bad Verhoeff, named
        ("A: your aadhar number is 2345 6789 0123", "aadhaar"),
        ("A: card 4111 1111 1111 1112 was declined", "card"),  # bad Luhn, named
        ("A: quote reference 2345 6789 0123", "number"),  # shaped like Aadhaar, unnamed
        ("A: ticket 4111 1111 1111 1112", "number"),
    ],
)
def test_ids_failing_their_checksum_are_still_masked(text: str, kind: str) -> None:
    call = _call(text)
    hits = detect_pii(call)
    assert {h.kind for h in hits} == {kind}
    redacted = redact_call(call, hits).turns[0].text
    assert len(redacted) == len(call.turns[0].text)
    assert not any(ch.isdigit() for ch in redacted)


def test_short_numbers_are_not_masked() -> None:
    call = _call("A: Your EMI of 12,540 is due on 5 January 2027")
    assert detect_pii(call) == []
