"""R1: contact only inside the permitted local-time window, and never inside a window the
borrower asked to avoid.

Interpretation (documented in docs/POLICY_PACK.md): the contact time is the call's start
time in the call's own time zone. A call that starts at 18:59 is inside the window.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor
from voxassure.policy.dsl import MetadataRule
from voxassure.schema import Finding
from voxassure.timeline import Step


def _minutes(hh_mm: str) -> int:
    hours, minutes = hh_mm.split(":")
    return int(hours) * 60 + int(minutes)


def in_window(minute_of_day: int, start: str, end: str) -> bool:
    """True if `minute_of_day` lies in [start, end). Handles windows that wrap midnight."""
    lo, hi = _minutes(start), _minutes(end)
    if lo <= hi:
        return lo <= minute_of_day < hi
    return minute_of_day >= lo or minute_of_day < hi


@dataclass(frozen=True)
class MetadataState:
    pass


class MetadataMonitor(Monitor[MetadataState, MetadataRule]):
    def init_state(self, ctx: CallContext) -> MetadataState:
        return MetadataState()

    def step(self, state: MetadataState, step: Step) -> tuple[MetadataState, list[Finding]]:
        return state, []

    def finish(self, state: MetadataState, ctx: CallContext) -> list[Finding]:
        local = self._local_start(ctx)
        if local is None:
            return [self.finding(1.0, "call start time or time zone unknown", force_uncertain=True)]
        minute = local.hour * 60 + local.minute
        clock = local.strftime("%H:%M")
        findings: list[Finding] = []
        consented = ctx.preference is not None and ctx.preference.consented_outside_hours
        if not in_window(minute, self.rule.window_start, self.rule.window_end) and not consented:
            message = (
                f"call started at {clock} local time, outside "
                f"{self.rule.window_start}-{self.rule.window_end}"
            )
            findings.append(self.finding(1.0, message))
        if ctx.preference is not None:
            for window in ctx.preference.avoid_windows:
                if in_window(minute, window.start, window.end):
                    message = (
                        f"call started at {clock}, inside the borrower's requested "
                        f"no-contact window {window.start}-{window.end}"
                    )
                    findings.append(self.finding(1.0, message))
                    break
        return findings

    @staticmethod
    def _local_start(ctx: CallContext) -> datetime | None:
        start = ctx.call.started_at
        if start is None:
            return None
        try:
            zone = ZoneInfo(ctx.call.tz)
        except (ZoneInfoNotFoundError, ValueError):
            return None
        if start.tzinfo is None:
            return start.replace(tzinfo=zone)
        return start.astimezone(zone)
