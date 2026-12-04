"""Render amounts, dates and rates the way agents say them (en, hi-en, ta-en).

Written independently of the auditor's number normaliser, so the evaluation measures
whether the normaliser reads what speakers say, not whether it agrees with itself.
"""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

ONES = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
        "eighteen", "nineteen")  # fmt: skip
TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")

HINDI = (
    "", "ek", "do", "teen", "chaar", "paanch", "chhah", "saat", "aath", "nau", "das",
    "gyaarah", "baarah", "terah", "chaudah", "pandrah", "solah", "satrah", "athaarah",
    "unnees", "bees", "ikkees", "baaees", "teis", "chaubees", "pachchees", "chhabbees",
    "sattaaees", "atthaaees", "untees", "tees", "ikattees", "battees", "taintees",
    "chauntees", "paintees", "chhattees", "saintees", "adtees", "untaalees", "chaalees",
    "iktaalees", "bayaalees", "taintaalees", "chauvaalees", "paintaalees", "chhiyaalees",
    "saintaalees", "adtaalees", "unchaas", "pachaas", "ikyaavan", "baavan", "tirepan",
    "chauvan", "pachpan", "chhappan", "sattaavan", "atthaavan", "unsath", "saath", "iksath",
    "baasath", "tirsath", "chausath", "painsath", "chhiyaasath", "sarsath", "adsath",
    "unhattar", "sattar", "ikhattar", "bahattar", "tihattar", "chauhattar", "pachhattar",
    "chhihattar", "sathattar", "athhattar", "unaasi", "assi", "ikyaasi", "bayaasi", "tiraasi",
    "chauraasi", "pachaasi", "chhiyaasi", "sattaasi", "athaasi", "navaasi", "nabbe",
    "ikyaanve", "baanve", "tiraanve", "chauraanve", "pachaanve", "chhiyaanve", "sattaanve",
    "atthaanve", "ninyaanve",
)  # fmt: skip

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")  # fmt: skip


def indian_grouping(value: int) -> str:
    """12540 -> '12,540'; 125000 -> '1,25,000'."""
    digits = str(value)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join([*groups, tail])


def _en_below_100(n: int) -> str:
    if n < 20:
        return ONES[n]
    tens, ones = divmod(n, 10)
    return TENS[tens] if ones == 0 else f"{TENS[tens]} {ONES[ones]}"


def _en_below_1000(n: int, use_and: bool) -> str:
    hundreds, rest = divmod(n, 100)
    parts: list[str] = []
    if hundreds:
        parts.append(f"{ONES[hundreds]} hundred")
    if rest:
        if hundreds and use_and:
            parts.append("and")
        parts.append(_en_below_100(rest))
    return " ".join(parts)


def english_words(value: int, use_and: bool = True) -> str:
    """Indian system: 125000 -> 'one lakh twenty five thousand'."""
    if value == 0:
        return "zero"
    crore, rest = divmod(value, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    parts: list[str] = []
    if crore:
        parts.append(f"{_en_below_1000(crore, use_and)} crore")
    if lakh:
        parts.append(f"{_en_below_100(lakh)} lakh")
    if thousand:
        parts.append(f"{_en_below_100(thousand)} thousand")
    if rest:
        parts.append(_en_below_1000(rest, use_and))
    return " ".join(parts)


def hindi_words(value: int) -> str:
    lakh, rest = divmod(value, 100_000)
    thousand, rest = divmod(rest, 1000)
    hundred, rest = divmod(rest, 100)
    parts: list[str] = []
    if lakh:
        parts.append(f"{HINDI[lakh]} lakh")
    if thousand:
        parts.append(f"{HINDI[thousand]} hazaar")
    if hundred:
        parts.append(f"{HINDI[hundred]} sau")
    if rest:
        parts.append(HINDI[rest])
    return " ".join(parts)


def money(rng: random.Random, value: Decimal, language: str, styles: tuple[str, ...]) -> str:
    """Say an amount in one of the family's styles."""
    amount = int(value)
    grouped = indian_grouping(amount)
    suffix = {"en": "rupees", "hi-en": "rupaye", "ta-en": "rupai"}[language]
    style = rng.choice(styles)
    if style == "symbol":
        return f"₹{grouped}"
    if style == "rs":
        return f"Rs. {grouped}"
    if style == "colloquial" and 1000 <= amount < 100_000:
        # "twelve thousand five forty": hundreds and tens said as two numbers.
        thousands, rest = divmod(amount, 1000)
        hundreds, tail = divmod(rest, 100)
        if hundreds and tail >= 10:
            head = english_words(thousands * 1000)
            return f"{head} {ONES[hundreds]} {_en_below_100(tail)} {suffix}"
    if style == "hindi_fraction" and 1500 <= amount < 100_000 and amount % 1000 == 500:
        # "saade baara hazaar" = 12,500.
        return f"saade {HINDI[amount // 1000]} hazaar {suffix}"
    if style in ("colloquial", "hindi_fraction"):
        style = "words"  # the amount has no such form; say it in words instead
    if style == "words" and amount < 10_000_000:
        if language == "hi-en":
            return f"{hindi_words(amount)} rupaye"
        return f"{english_words(amount, use_and=rng.random() < 0.5)} rupees"
    if style == "lakh" and amount >= 100_000 and amount % 1000 == 0:
        lakhs = Decimal(amount) / Decimal(100_000)
        return f"{lakhs.normalize():f} lakh rupees"
    return f"{grouped} {suffix}"


def day_month(rng: random.Random, day: date, styles: tuple[str, ...]) -> str:
    month = MONTHS[day.month - 1]
    style = rng.choice(styles)
    if style == "month_first":
        return f"{month} {day.day}"
    if style == "ordinal":
        suffix = (
            "th" if 11 <= day.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day.day % 10, "th")
        )
        return f"{day.day}{suffix} of {month}"
    if style == "numeric":
        return f"{day.day:02d}/{day.month:02d}/{day.year}"
    if style == "hindi_day":
        return f"{HINDI[day.day]} {month}"
    return f"{day.day} {month}"


def percent(rng: random.Random, value: Decimal, styles: tuple[str, ...]) -> str:
    text = f"{value.normalize():f}"
    style = rng.choice(styles)
    if style == "word":
        return f"{text} percent"
    if style == "per_cent":
        return f"{text} per cent"
    return f"{text}%"
