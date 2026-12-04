"""I10 - no rule fires outside its applies_when scope."""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import audit_one, policy
from tests.strategies import calls
from voxassure.system_rules import SYSTEM_RULE_IDS


@given(st.sampled_from(["recovery", "reminder", "service"]).flatmap(lambda p: calls(purpose=p)))
def test_inv_i10_rules_fire_only_where_they_apply(call: dict[str, Any]) -> None:
    verdict = audit_one(call)
    scope = {rule.id: set(rule.applies_when.purpose) for rule in policy().pack.rules}
    for rule_id in verdict.rules_evaluated:
        assert call["purpose"] in scope[rule_id]
    for finding in verdict.findings:
        if finding.rule not in SYSTEM_RULE_IDS:
            assert call["purpose"] in scope[finding.rule], finding


def test_inv_i10_reminder_runs_only_the_baseline_subset() -> None:
    from tests.helpers import build_call

    verdict = audit_one(build_call(purpose="reminder"))
    assert set(verdict.rules_evaluated) == {"R3", "R5a", "R10", "G1", "G2", "G3", "Q1"}
