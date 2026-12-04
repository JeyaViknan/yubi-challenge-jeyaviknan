"""Rules that need state across calls, keyed by borrower (R9: excessive calling).

The batch is grouped by borrower and each borrower's calls are walked in start-time
order, so the result does not depend on input order or on how work is split across
workers. In a streaming deployment the same per-borrower state would live in a keyed
store (e.g. Redis) behind a stream partitioned by borrower_id.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta

from voxassure.context import effective_purpose
from voxassure.policy.dsl import Defaults, WindowCountRule
from voxassure.schema import Call, Finding, Outcome, Tier


def _finding(rule: WindowCountRule, outcome: Outcome, message: str) -> Finding:
    return Finding(
        rule=rule.id,
        severity=rule.severity,
        outcome=outcome,
        tier=Tier.EXACT,
        turn_idx=None,
        span=None,
        cite=rule.cite,
        confidence=1.0,
        message=message,
    )


def window_count_findings(
    rule: WindowCountRule, calls: list[Call], defaults: Defaults
) -> dict[str, list[Finding]]:
    """Findings per call_id for calls that exceed any rolling-window limit.

    Only calls to which the rule applies are counted. A call with no borrower or no start
    time cannot be placed in any window, so it gets an UNCERTAIN finding. Only call
    metadata is read (borrower, start time, purpose), never the transcript.
    """
    out: dict[str, list[Finding]] = {}
    by_borrower: dict[str, list[tuple[datetime, str]]] = {}
    for call in calls:
        if effective_purpose(call, defaults) not in rule.applies_when.purpose:
            continue
        if call.borrower_id is None or call.started_at is None or call.started_at.tzinfo is None:
            reason = "borrower id or timezone-aware start time missing; cannot count calls"
            out.setdefault(call.call_id, []).append(_finding(rule, Outcome.UNCERTAIN, reason))
            continue
        by_borrower.setdefault(call.borrower_id, []).append((call.started_at, call.call_id))

    for borrower in sorted(by_borrower):
        in_order = sorted(by_borrower[borrower])
        for limit in rule.limits:
            window = timedelta(hours=limit.window_hours)
            recent: deque[datetime] = deque()
            for started, call_id in in_order:
                while recent and started - recent[0] >= window:
                    recent.popleft()
                recent.append(started)
                if len(recent) > limit.max_calls:
                    message = (
                        f"call {len(recent)} to borrower {borrower} within "
                        f"{limit.window_hours}h (limit {limit.max_calls})"
                    )
                    out.setdefault(call_id, []).append(_finding(rule, Outcome.VIOLATION, message))
    return out
