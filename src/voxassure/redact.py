"""PII detection and length-preserving redaction.

Detectors (G1, invariant I5):
- Aadhaar: 12 digits, first digit 2-9, valid Verhoeff check digit;
- PAN: five letters, four digits, one letter;
- payment card: 13-19 digits with a valid Luhn checksum;
- Indian mobile number: 10 digits starting 6-9, optionally prefixed by 91 or 0;
- email address.

Digits may be written ("98765 43210") or spoken ("nine eight seven ..."), and may be split
across consecutive turns of the same speaker. Redaction replaces every letter and digit in
a detected span with '#', keeping the text length, so every finding span stays valid on
the redacted text that is the only text ever written to an output.

A run shaped like an Aadhaar (12 digits, first 2-9) or a card (13-19 digits) that fails
its checksum is still masked: a misheard or hand-typed identifier is still personal data.
It counts as an identifier for G1 only when the turn names it ("Aadhaar", "card");
otherwise its kind is "number", which is masked but is not a finding.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from voxassure.normalize.numbers import digit_groups
from voxassure.schema import Call, Turn

_PAN_RE = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")

# Verhoeff tables (dihedral group D5).
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]  # fmt: skip
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]  # fmt: skip


def verhoeff_valid(number: str) -> bool:
    """True if the last digit of `number` is a correct Verhoeff check digit."""
    check = 0
    for position, char in enumerate(reversed(number)):
        check = _D[check][_P[position % 8][int(char)]]
    return check == 0


def luhn_valid(number: str) -> bool:
    total = 0
    for position, char in enumerate(reversed(number)):
        digit = int(char)
        if position % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def classify_digits(digits: str) -> str | None:
    """The PII kind of a digit string, or None."""
    if len(digits) == 12 and digits[0] in "23456789" and verhoeff_valid(digits):
        return "aadhaar"
    if len(digits) == 10 and digits[0] in "6789":
        return "phone"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return "phone"
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return "phone"
    if 13 <= len(digits) <= 19 and luhn_valid(digits):
        return "card"
    return None


# Words that name an identifier, so a run that fails its checksum still counts for G1.
_NAMES_ID = {
    "aadhaar": re.compile(r"\b(?:aadhaa?r|uid)\b", re.IGNORECASE),
    "card": re.compile(r"\bcard\b", re.IGNORECASE),
}


def classify_unchecked(digits: str) -> str | None:
    """The identifier a digit string is shaped like, ignoring checksums, or None."""
    if len(digits) == 12 and digits[0] in "23456789":
        return "aadhaar"
    if 13 <= len(digits) <= 19:
        return "card"
    return None


@dataclass(frozen=True)
class PiiHit:
    turn_idx: int
    kind: str
    span: tuple[int, int]


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            if chars[i].isalnum():
                chars[i] = "#"
    return "".join(chars)


def _pieces(turn: Turn) -> list[list[tuple[str, tuple[int, int]]]]:
    return digit_groups(turn.text)


def detect_pii(call: Call, allowed: frozenset[str] = frozenset()) -> list[PiiHit]:
    """Every PII occurrence in the call. `allowed` lists values that are not personal data
    in this context (for example the lender's published grievance phone and email)."""
    return detect_pii_in_turns(call.turns, allowed)


def detect_pii_in_turns(
    call_turns: Sequence[Turn], allowed: frozenset[str] = frozenset()
) -> list[PiiHit]:
    """`detect_pii` over some turns of a call (the inline guard passes the latest run)."""
    hits: list[PiiHit] = []
    turns = sorted(call_turns, key=lambda t: t.idx)
    for turn in turns:
        for match in _PAN_RE.finditer(turn.text):
            hits.append(PiiHit(turn.idx, "pan", match.span()))
        for match in _EMAIL_RE.finditer(turn.text):
            if match.group(0).lower() not in allowed:
                hits.append(PiiHit(turn.idx, "email", match.span()))

    # Digit runs, including runs that continue into the next turn of the same speaker.
    pieces: list[tuple[int, str, tuple[int, int]]] = []  # (turn_idx, digits, span)
    previous: Turn | None = None
    groups: list[list[tuple[int, str, tuple[int, int]]]] = []
    for turn in turns:
        turn_groups = _pieces(turn)
        for k, turn_group in enumerate(turn_groups):
            entries = [(turn.idx, digits, span) for digits, span in turn_group]
            continues = (
                k == 0
                and pieces
                and previous is not None
                and previous.speaker is turn.speaker
                and previous.idx == turn.idx - 1
            )
            if continues:
                pieces.extend(entries)
            else:
                if pieces:
                    groups.append(pieces)
                pieces = list(entries)
        if not turn_groups and pieces:
            groups.append(pieces)
            pieces = []
        previous = turn
    if pieces:
        groups.append(pieces)

    allowed_digits = {re.sub(r"\D", "", value) for value in allowed}
    text_of = {turn.idx: turn.text for turn in turns}
    for group in groups:
        for i in range(len(group)):
            acc = ""
            for j in range(i, len(group)):
                acc += group[j][1]
                if len(acc) > 19:
                    break
                if acc in allowed_digits:
                    continue
                kind = classify_digits(acc)
                if kind is None:
                    shape = classify_unchecked(acc)
                    if shape is None:
                        continue
                    run_turns = {turn_idx for turn_idx, _, _ in group[i : j + 1]}
                    named = any(_NAMES_ID[shape].search(text_of[t]) for t in run_turns)
                    kind = shape if named else "number"
                for turn_idx, _, span in group[i : j + 1]:
                    hits.append(PiiHit(turn_idx, kind, span))
    # A "number" piece already covered by a real identifier adds nothing.
    covered = {(h.turn_idx, h.span) for h in hits if h.kind != "number"}
    hits = [h for h in hits if h.kind != "number" or (h.turn_idx, h.span) not in covered]
    return sorted(set(hits), key=lambda h: (h.turn_idx, h.span, h.kind))


def redact_turn(turn: Turn, hits: Sequence[PiiHit]) -> Turn:
    """A copy of one turn with its PII spans masked (length-preserving)."""
    spans = [hit.span for hit in hits if hit.turn_idx == turn.idx]
    if not spans:
        return turn
    return turn.model_copy(update={"text": _mask(turn.text, spans)})


def redact_call(call: Call, hits: list[PiiHit]) -> Call:
    """A copy of the call with every PII span masked (length-preserving)."""
    by_turn: dict[int, list[tuple[int, int]]] = {}
    for hit in hits:
        by_turn.setdefault(hit.turn_idx, []).append(hit.span)
    turns = tuple(
        turn.model_copy(update={"text": _mask(turn.text, by_turn[turn.idx])})
        if turn.idx in by_turn
        else turn
        for turn in call.turns
    )
    return call.model_copy(update={"turns": turns})
