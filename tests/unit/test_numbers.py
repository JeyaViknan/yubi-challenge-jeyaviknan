from decimal import Decimal

import pytest

from voxassure.normalize.numbers import digit_groups, extract_quantities


def _money(text: str) -> list[Decimal]:
    return [q.value for q in extract_quantities(text) if q.kind == "money" and q.value is not None]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("₹12,540", "12540"),
        ("Rs. 1,23,456/- due", "123456"),
        ("INR 12540.50", "12540.50"),
        ("12,540 rupees", "12540"),
        ("1.2 lakh rupees", "120000"),
        ("2 crore 50 lakh", "25000000"),
        ("12k", "12000"),
        ("twelve thousand five hundred forty rupees", "12540"),
        ("twelve thousand four fifty rupees", "12450"),
        ("one hundred and twenty rupees", "120"),
        ("one lakh twenty three thousand rupees", "123000"),
        ("saade baara hazaar", "12500"),
        ("dedh lakh", "150000"),
        ("sawa do lakh", "225000"),
        ("paune teen hazaar", "2750"),
        ("do sau rupaye", "200"),
        ("pannendu aayiram anju nooru roobai", "12500"),
        ("pannendu aayiram anju nooru naarpadhu roobai", "12540"),
    ],
)
def test_money(text: str, value: str) -> None:
    assert _money(text) == [Decimal(value)]


@pytest.mark.parametrize(
    "text", ["aapke saath baat karte hain", "do you have a minute", "five minutes"]
)
def test_ordinary_words_are_not_money(text: str) -> None:
    assert _money(text) == []


@pytest.mark.parametrize(
    ("text", "day", "month"),
    [
        ("due on 5 December", 5, 12),
        ("by December 5th", 5, 12),
        ("5th Dec", 5, 12),
        ("05/12/2026", 5, 12),
        ("paanch tareekh tak", 5, None),
        ("anju thethi kulla", 5, None),
        ("do tareekh", 2, None),
    ],
)
def test_dates(text: str, day: int, month: int | None) -> None:
    dates = [q for q in extract_quantities(text) if q.kind == "date"]
    assert [(q.day, q.month) for q in dates] == [(day, month)]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("14.5 percent", "14.5"),
        ("14.5%", "14.5"),
        ("chaudah pratishat", "14"),
        ("18 per cent", "18"),
    ],
)
def test_percent(text: str, value: str) -> None:
    pct = [q.value for q in extract_quantities(text) if q.kind == "percent"]
    assert pct == [Decimal(value)]


def test_spans_cover_the_spoken_words() -> None:
    text = "Your dues are twelve thousand four fifty rupees today."
    (q,) = extract_quantities(text)
    assert text[q.span[0] : q.span[1]] == "twelve thousand four fifty rupees"


def test_digit_groups_split_on_words_not_on_spaces() -> None:
    groups = digit_groups("call 98765 43210, or nine eight double five, thanks 12")
    assert ["".join(p for p, _ in g) for g in groups] == ["9876543210", "9855", "12"]
