"""Borrowers, accounts and contact preferences for the synthetic data set."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from voxassure.redact import verhoeff_valid

LENDERS = ("Example Finance", "Sample Lending", "Demo Credit", "Placeholder Capital")
AGENT_NAMES = ("Asha", "Priya", "Ravi", "Meena", "Arjun", "Kavya", "Divya", "Karthik")
FIRST_NAMES = (
    "Rahul", "Anita", "Suresh", "Lakshmi", "Vikram", "Deepa", "Manoj", "Revathi", "Imran",
    "Fatima", "Joseph", "Mary", "Gurpreet", "Harleen", "Sanjay", "Pooja", "Ramesh", "Kamala",
    "Arun", "Bhavani", "Naveen", "Sunita", "Prakash", "Geetha", "Ajay", "Nirmala", "Farhan",
    "Shalini", "Venkat", "Usha",
)  # fmt: skip
SURNAMES = (
    "Sharma", "Iyer", "Reddy", "Khan", "Patel", "Nair", "Singh", "Das", "Pillai", "Gupta",
    "Mehta", "Rao", "Menon", "Joshi", "Fernandes", "Kumar", "Murugan", "Banerjee",
)  # fmt: skip
OFFICERS = ("R. Krishnan", "S. Mukherjee", "A. Thomas", "P. Venkatesh")
REFERENCE_DAY = date(2026, 11, 30)
AVOID_CHOICES = ((13 * 60, 14 * 60 + 30), (9 * 60, 10 * 60), (18 * 60, 19 * 60))


@dataclass(frozen=True)
class Borrower:
    borrower_id: str
    name: str
    lender: str
    phone: str  # 10 digits
    aadhaar: str  # 12 digits, valid check digit
    pan: str
    dob: str  # spoken form, e.g. "12 March 1985"
    account: dict[str, Any]
    preference: dict[str, Any] | None
    avoid: tuple[tuple[int, int], ...]
    consented_outside_hours: bool

    @property
    def amount_due(self) -> Decimal:
        return Decimal(self.account["amount_due_inr"])

    @property
    def emi(self) -> Decimal:
        return Decimal(self.account["known_amounts_inr"]["emi"])

    @property
    def late_fee(self) -> Decimal:
        return Decimal(self.account["known_amounts_inr"]["late_fee"])

    @property
    def due_date(self) -> date:
        return date.fromisoformat(self.account["due_date"])

    @property
    def rate(self) -> Decimal:
        return Decimal(self.account["interest_rate_pct"])

    def offers(self) -> list[dict[str, Any]]:
        offers: list[dict[str, Any]] = self.account["authorised_offers"]
        return offers


def _aadhaar(rng: random.Random) -> str:
    body = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    for check in range(10):
        if verhoeff_valid(body + str(check)):
            return body + str(check)
    raise AssertionError("a Verhoeff check digit always exists")


def _pan(rng: random.Random) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    head = "".join(rng.choice(letters) for _ in range(3)) + "P" + rng.choice(letters)
    return head + "".join(str(rng.randint(0, 9)) for _ in range(4)) + rng.choice(letters)


def _offers(rng: random.Random, late_fee: Decimal) -> list[dict[str, Any]]:
    offers: list[dict[str, Any]] = []
    if rng.random() < 0.6:
        offers.append({"kind": "waiver", "max_pct": str(rng.choice((10, 25, 50)))})
    if rng.random() < 0.2:
        offers.append({"kind": "discount", "max_pct": str(rng.choice((5, 10)))})
    if rng.random() < 0.15:
        offers.append({"kind": "settlement", "max_pct": str(rng.choice((10, 20)))})
    if rng.random() < 0.3:
        offers.append({"kind": "restructure"})
    return offers


def make_borrower(rng: random.Random, number: int) -> Borrower:
    borrower_id = f"b_{number:05d}"
    lender = rng.choice(LENDERS)
    if rng.random() < 0.7:
        emi = Decimal(rng.randrange(1500, 15000, 10))
    else:
        emi = Decimal(rng.randrange(15000, 60000, 100))
    months = rng.choice((1, 1, 2, 3))
    late_fee = Decimal(rng.randrange(250, 1550, 50))
    amount_due = emi * months + late_fee
    due = REFERENCE_DAY - timedelta(days=rng.randint(3, 75))
    rate = Decimal(rng.randrange(21, 49)) / 2  # 10.5% .. 24%
    phone = str(rng.randint(6, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(9))
    officer = rng.choice(OFFICERS)
    officer_phone = "1800" + "".join(str(rng.randint(0, 9)) for _ in range(7))
    account: dict[str, Any] = {
        "account_ref": f"acct_{number:05d}",
        "borrower_id": borrower_id,
        "amount_due_inr": str(amount_due),
        "known_amounts_inr": {"emi": str(emi), "late_fee": str(late_fee)},
        "due_date": due.isoformat(),
        "interest_rate_pct": str(rate),
        "dpd": (REFERENCE_DAY - due).days,
        "authorised_offers": _offers(rng, late_fee),
        "grievance_officer": {
            "name": officer,
            "email": "grievance@" + lender.lower().replace(" ", "") + ".example",
            "phone": officer_phone,
        },
        "lender_name": lender,
    }
    avoid: tuple[tuple[int, int], ...] = ()
    preference: dict[str, Any] | None = None
    consented = rng.random() < 0.05
    if rng.random() < 0.2:
        avoid = (rng.choice(AVOID_CHOICES),)
    if avoid or consented:
        preference = {
            "borrower_id": borrower_id,
            "avoid_windows": [
                {"start": f"{s // 60:02d}:{s % 60:02d}", "end": f"{e // 60:02d}:{e % 60:02d}"}
                for s, e in avoid
            ],
            "consented_outside_hours": consented,
        }
    months_of_year = ("January", "February", "March", "April", "May", "June", "July",
                      "August", "September", "October", "November", "December")  # fmt: skip
    dob = f"{rng.randint(1, 28)} {rng.choice(months_of_year)} {rng.randint(1960, 2000)}"
    return Borrower(
        borrower_id=borrower_id,
        name=f"{rng.choice(FIRST_NAMES)} {rng.choice(SURNAMES)}",
        lender=lender,
        phone=phone,
        aadhaar=_aadhaar(rng),
        pan=_pan(rng),
        dob=dob,
        account=account,
        preference=preference,
        avoid=avoid,
        consented_outside_hours=consented,
    )
