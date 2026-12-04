"""I4 - every finding's turn exists, its span lies inside that turn's text, its rule id
exists in the loaded pack (or is a system rule), and every verdict lists its rules."""

from typing import Any

from hypothesis import given

from tests.helpers import audit_one, policy
from tests.strategies import calls
from voxassure.system_rules import SYSTEM_RULE_IDS


@given(calls())
def test_inv_i04_findings_point_at_real_evidence(call: dict[str, Any]) -> None:
    verdict = audit_one(call)
    texts = {turn["idx"]: turn["text"] for turn in call["turns"]}
    known = policy().pack.rule_ids | SYSTEM_RULE_IDS
    assert verdict.rules_evaluated
    for finding in verdict.findings:
        assert finding.rule in known
        assert finding.rule in set(verdict.rules_evaluated) | SYSTEM_RULE_IDS
        if finding.turn_idx is not None:
            assert finding.turn_idx in texts
        if finding.span is not None:
            assert finding.turn_idx is not None
            start, end = finding.span
            assert 0 <= start < end <= len(texts[finding.turn_idx])
