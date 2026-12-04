"""What the T3 review band costs, measured on a batch.

Token counts use a characters / 4 proxy (no tokenizer is shipped); the report says so.
Every band turn sent to the default human queue becomes a T3 finding, so the T3 findings
of a run are the requests an LLM judge would have received.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from pathlib import Path

from voxassure.fuzzy.judges import RUBRIC_DIR, rubric
from voxassure.schema import Call, Speaker, Tier, Verdict

CHARS_PER_TOKEN = 4
REQUEST_OVERHEAD_CHARS = 200  # JSON keys and the rule title
ANSWER_TOKENS = 40  # {"decision": ..., "confidence": ..., "reason": "..."}
CALLS_PER_DAY = 100_000


def _previous_customer_text(call: Call, turn_idx: int) -> str:
    text = ""
    for turn in call.turns:
        if turn.idx >= turn_idx:
            break
        if turn.speaker is Speaker.CUSTOMER:
            text = turn.text
    return text


def request_tokens(rule_text: str, turn_text: str, context: str) -> int:
    chars = len(rule_text) + len(turn_text) + len(context) + REQUEST_OVERHEAD_CHARS
    return math.ceil(chars / CHARS_PER_TOKEN) + ANSWER_TOKENS


def judge_tokens(
    verdicts: Iterable[Verdict], calls: Iterable[Call], rubric_dir: Path = RUBRIC_DIR
) -> tuple[int, int]:
    """(number of judge requests, estimated tokens) for the T3 findings of a run."""
    by_id = {call.call_id: call for call in calls}
    rubrics: dict[str, str] = {}
    requests = 0
    tokens = 0
    for verdict in verdicts:
        call = by_id.get(verdict.call_id)
        for finding in verdict.findings:
            if finding.tier is not Tier.T3 or finding.turn_idx is None or call is None:
                continue
            turn = next((t for t in call.turns if t.idx == finding.turn_idx), None)
            if turn is None:
                continue
            if finding.rule not in rubrics:
                rubrics[finding.rule] = rubric(finding.rule, rubric_dir)
            context = _previous_customer_text(call, finding.turn_idx)
            requests += 1
            tokens += request_tokens(rubrics[finding.rule], turn.text, context)
    return requests, tokens


def tokens_per_day(tokens: int, n_calls: int, calls_per_day: int = CALLS_PER_DAY) -> int:
    if n_calls == 0:
        return 0
    return round(tokens / n_calls * calls_per_day)
