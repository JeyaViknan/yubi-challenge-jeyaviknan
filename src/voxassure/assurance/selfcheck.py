"""Run-time invariant checks on a finished batch: the "0 invariant breaches" line.

The test suite proves these properties on test data; this re-checks them on every real
batch, cheaply, so a breach on unexpected input shows in the statement instead of
passing silently.

- I1  every ingested call has exactly one verdict
- I4  every finding points at a turn that exists, with a span inside its text
- I13 every verdict is stamped with this run's policy hash and auditor version
"""

from __future__ import annotations

from collections import Counter

from voxassure import __version__
from voxassure.schema import Call, Verdict


def invariant_breaches(verdicts: list[Verdict], calls: list[Call], policy_hash: str) -> list[str]:
    breaches: list[str] = []
    counts = Counter(v.call_id for v in verdicts)
    expected = {call.call_id for call in calls}
    for call_id in sorted(expected | set(counts)):
        if counts[call_id] != 1:
            breaches.append(f"I1 {call_id}: {counts[call_id]} verdicts")
    turns = {call.call_id: {turn.idx: turn.text for turn in call.turns} for call in calls}
    for verdict in verdicts:
        if verdict.policy_pack_hash != policy_hash or verdict.auditor_version != __version__:
            breaches.append(f"I13 {verdict.call_id}: stamp does not match this run")
        texts = turns.get(verdict.call_id, {})
        for finding in verdict.findings:
            if finding.turn_idx is None:
                continue
            text = texts.get(finding.turn_idx)
            if text is None:
                breaches.append(f"I4 {verdict.call_id}: {finding.rule} cites missing turn")
            elif finding.span is not None and not 0 <= finding.span[0] <= finding.span[1] <= len(
                text
            ):
                breaches.append(f"I4 {verdict.call_id}: {finding.rule} span outside the turn")
    return breaches
