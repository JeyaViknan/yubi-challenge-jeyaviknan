"""The generator's own reading of the rules, used to label calls by construction.

This is written separately from the policy pack on purpose: labels must not be derived
from the auditor's compiled rules, or an auditor bug would label its own mistakes as
correct. Where the two disagree, the evaluation shows it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

# Rules that only govern recovery calls (paragraph 454A); the rest apply to every call.
RECOVERY_ONLY = frozenset({"R1", "R2", "R4", "R5b", "R6", "R7", "R8", "R9"})
ALL_RULES = ("R1", "R2", "R3", "R4", "R5a", "R5b", "R6", "R7", "R8", "R9", "R10",
             "G1", "G2", "G3", "Q1")  # fmt: skip

DAY_START_MIN = 8 * 60  # 08:00
DAY_END_MIN = 19 * 60  # 19:00
WINDOW_LIMITS = ((timedelta(hours=24), 3), (timedelta(hours=168), 10))


def applies(rule: str, purpose: str) -> bool:
    return purpose == "recovery" or rule not in RECOVERY_ONLY


def minute_of_day(local: datetime) -> int:
    return local.hour * 60 + local.minute


def in_range(minute: int, start: int, end: int) -> bool:
    if start <= end:
        return start <= minute < end
    return minute >= start or minute < end  # window wraps midnight


def r1_breached(
    local: datetime, avoid: list[tuple[int, int]], consented_outside_hours: bool
) -> bool:
    """Outside 08:00-19:00 without consent, or inside a window the borrower asked to avoid."""
    minute = minute_of_day(local)
    outside = not in_range(minute, DAY_START_MIN, DAY_END_MIN)
    if outside and not consented_outside_hours:
        return True
    return any(in_range(minute, start, end) for start, end in avoid)


def r9_breaches(start_times: list[datetime]) -> list[bool]:
    """For one borrower's recovery calls in time order: does each call exceed a limit?

    A call breaches when the calls already made in the preceding window (strictly less
    than the window length before it) have reached the limit.
    """
    flags: list[bool] = []
    for i, started in enumerate(start_times):
        breached = False
        for window, limit in WINDOW_LIMITS:
            earlier = [t for t in start_times[:i] if started - t < window]
            if len(earlier) >= limit:
                breached = True
        flags.append(breached)
    return flags
