"""Hand-written golden calls: one positive and one negative case per rule, exact verdicts.

Each case in `cases/` states the expected verdict and the exact set of findings
(rule, outcome, and turn where it matters). Any extra or missing finding fails the test.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.helpers import audit_one, build_call

CASES = sorted((Path(__file__).parent / "cases").glob("*.yaml"))


def _load(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data: dict[str, Any] = yaml.safe_load(handle)
    return data


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_golden_case(path: Path) -> None:
    case = _load(path)
    call = build_call(**case.get("call", {}))
    verdict = audit_one(
        call,
        preference=case.get("preference"),
        with_account=case.get("account", "default") != "none",
    )
    expected = case["expect"]
    got = sorted((f.rule, f.outcome.value) for f in verdict.findings)
    want = sorted((f["rule"], f["outcome"]) for f in expected["findings"])
    detail = [(f.rule, f.outcome.value, f.turn_idx, f.message) for f in verdict.findings]
    assert got == want, detail
    for spec in expected["findings"]:
        if "turn_idx" in spec:
            turns = [f.turn_idx for f in verdict.findings if f.rule == spec["rule"]]
            assert spec["turn_idx"] in turns, detail
    assert verdict.verdict.value == expected["verdict"], detail


def test_there_are_enough_golden_cases() -> None:
    assert len(CASES) >= 30
