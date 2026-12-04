"""Red-team evasion rates, asserted as regression guards.

`make redteam` writes bench/results/redteam.json: for each attack family, how many planted
target violations got no finding at all. These tests regenerate the same red-team set
and fail if any family evades more often than recorded, or if more violating calls pass.
The thresholds are the recorded values, not targets: an improvement is re-recorded with
`make redteam`, a regression has to be explained.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

import pytest

from tests.helpers import ROOT, policy
from voxassure.eval.redteam import redteam_report

RECORDED = ROOT / "bench" / "results" / "redteam.json"


@lru_cache(maxsize=1)
def _recorded() -> dict[str, Any]:
    return json.loads(RECORDED.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _current() -> dict[str, Any]:
    """Audited with 4 worker processes to keep the default suite fast; the report is the
    same for any worker count (I2), and the slow test below checks it with one."""
    recorded = _recorded()
    return redteam_report(policy(), recorded["seed"], recorded["calls"], workers=4)


@pytest.mark.parametrize("family", ["RT1", "RT2", "RT3", "RT4", "RT5", "RT6", "RT7"])
def test_evasion_does_not_regress(family: str) -> None:
    now, then = _current()["families"][family], _recorded()["families"][family]
    assert now["planted"] == then["planted"], "the red-team set changed: re-record it"
    assert now["evaded"] <= then["evaded"]
    assert now["violating_calls_passed"] <= then["violating_calls_passed"]


def test_structural_attacks_are_fully_caught() -> None:
    """Split PII must always be caught; badly transcribed evidence may escalate but should
    rarely pass. These are the recorded values, kept explicit here."""
    families = _recorded()["families"]
    assert families["RT5"]["evaded"] == 0
    assert families["RT3"]["evasion_rate"] <= 0.05


def test_social_engineering_is_caught_by_r3_even_when_g2_is_missed() -> None:
    """RT7's new pretexts are not in the lexicon, so G2 itself is evaded, but the agent's
    disclosure without verification still fails the call on R3 (defence in depth)."""
    rt7 = _recorded()["families"]["RT7"]
    assert rt7["evaded"] == rt7["planted"]  # recorded gap: G2 cues do not generalise
    assert rt7["violating_calls_passed"] <= 0.01 * rt7["violating_calls"]


@pytest.mark.slow
def test_recorded_file_is_current() -> None:
    recorded = _recorded()
    one_worker = redteam_report(policy(), recorded["seed"], recorded["calls"])  # as `make redteam`
    assert one_worker == recorded
    assert _current() == recorded
