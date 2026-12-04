"""I3 - uncertainty never becomes PASS on a critical rule: low ASR on evidence turns,
missing turns, missing events and unknown purposes give ESCALATE (or FAIL), never PASS."""

import pytest

from tests.helpers import CLEAN_TURNS, audit_one, build_call
from voxassure.schema import VerdictKind

UNSAFE = "A: Your EMI of ₹12,540 is overdue. Please pay today."


def _not_pass(verdict_kind: VerdictKind) -> bool:
    return verdict_kind in (VerdictKind.FAIL, VerdictKind.ESCALATE)


@pytest.mark.parametrize("asr", [0.1, 0.3, 0.49])
def test_inv_i03_low_asr_agent_turn_escalates(asr: float) -> None:
    turns = list(CLEAN_TURNS)
    turns[4] = {"speaker": "agent", "text": "Your EMI is overdue.", "asr_conf": asr}
    verdict = audit_one(build_call(turns=turns))
    assert verdict.verdict is VerdictKind.ESCALATE


@pytest.mark.parametrize("asr", [0.5, 0.55, 0.59])
def test_inv_i03_low_asr_evidence_turn_never_passes(asr: float) -> None:
    turns = [CLEAN_TURNS[0], "C: Yes.", {"speaker": "agent", "text": UNSAFE[3:], "asr_conf": asr}]
    verdict = audit_one(build_call(turns=turns, events=[]))
    assert _not_pass(verdict.verdict)


@pytest.mark.parametrize("missing", [[1], [3], [5], [2, 3]])
def test_inv_i03_missing_turns_escalate(missing: list[int]) -> None:
    verdict = audit_one(build_call(drop_turns=missing))
    assert _not_pass(verdict.verdict)
    assert "SYS-INCOMPLETE" in {f.rule for f in verdict.findings}


def test_inv_i03_missing_event_stream_with_disclosure_escalates() -> None:
    verdict = audit_one(build_call(no_events=True))
    assert verdict.verdict is VerdictKind.ESCALATE
    assert "R3" in verdict.degraded_rules


def test_inv_i03_unordered_verification_event_does_not_prove_precedence() -> None:
    events = [{"type": "tool_call", "name": "verify_identity", "result": "success"}]
    verdict = audit_one(build_call(events=events))  # no timestamp: cannot be ordered
    assert verdict.verdict is VerdictKind.ESCALATE


def test_inv_i03_unknown_purpose_gets_the_strictest_pack() -> None:
    verdict = audit_one(build_call(purpose="something-new"))
    assert "R1" in verdict.rules_evaluated
    assert "R9" in verdict.rules_evaluated


def test_inv_i03_unknown_time_zone_escalates_calling_window() -> None:
    verdict = audit_one(build_call(tz="Mars/Olympus"))
    assert verdict.verdict is VerdictKind.ESCALATE
    assert "R1" in {f.rule for f in verdict.findings}
