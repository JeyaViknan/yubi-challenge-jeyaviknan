import pytest

from voxassure.assurance.stats import wilson_interval
from voxassure.eval.metrics import evaluate
from voxassure.schema import Finding, Label, Outcome, Severity, Tier, Verdict, VerdictKind


def test_wilson_interval_known_values() -> None:
    low, high = wilson_interval(5, 10)
    assert round(low, 4) == 0.2366
    assert round(high, 4) == 0.7634
    low, high = wilson_interval(0, 10)
    assert low == 0.0
    assert round(high, 4) == 0.2775
    assert wilson_interval(0, 0) == (0.0, 1.0)
    low, high = wilson_interval(10, 10)
    assert high == 1.0
    assert round(low, 4) == 0.7225
    with pytest.raises(ValueError, match="between 0 and n"):
        wilson_interval(11, 10)


def _finding(rule: str, outcome: Outcome, turn: int | None = None) -> Finding:
    return Finding(rule=rule, severity=Severity.MAJOR, outcome=outcome, tier=Tier.EXACT,
                   turn_idx=turn, span=None, cite="x", confidence=0.9, message="m")  # fmt: skip


def _verdict(call_id: str, kind: VerdictKind, findings: list[Finding]) -> Verdict:
    return Verdict(call_id=call_id, verdict=kind, findings=tuple(findings),
                   rules_evaluated=("R2", "R3"), degraded_rules=(), policy_pack_hash="h",
                   auditor_version="v", input_hash="i")  # fmt: skip


def _label(call_id: str, violations: list[tuple[str, int]]) -> Label:
    rows = [{"rule": rule, "turn_idx": turn} for rule, turn in violations]
    return Label.model_validate({"call_id": call_id, "violations": rows, "split": "dev"})


def test_evaluate_counts_both_operating_points() -> None:
    verdicts = [
        _verdict("a", VerdictKind.FAIL, [_finding("R3", Outcome.VIOLATION, 4)]),
        _verdict("b", VerdictKind.ESCALATE, [_finding("R3", Outcome.UNCERTAIN, 2)]),
        _verdict("c", VerdictKind.FAIL, [_finding("R3", Outcome.VIOLATION)]),
        _verdict("d", VerdictKind.PASS, []),
        _verdict("e", VerdictKind.PASS, []),
    ]
    labels = [
        _label("a", [("R3", 4)]),
        _label("b", [("R3", 9)]),
        _label("c", []),
        _label("d", [("R4", 1)]),
    ]
    metrics = evaluate(verdicts, labels)
    r3 = metrics["rules"]["R3"]["dev"]
    assert (r3["fail"]["tp"], r3["fail"]["fp"], r3["fail"]["fn"]) == (1, 1, 1)
    assert r3["fail_or_escalate"]["recall"] == 1.0
    assert r3["fail_or_escalate"]["precision"] == round(2 / 3, 4)
    assert r3["turn_localisation"] == 0.5
    assert metrics["rules"]["R2"]["all"]["fail"]["recall"] is None
    assert metrics["unevaluated_rules"] == ["R4"]
    assert metrics["calls_without_label"] == 1
    assert metrics["verdicts_by_truth"]["dev/clean"] == {"FAIL": 1}


def test_by_family_counts_evasions() -> None:
    verdicts = [
        _verdict("a", VerdictKind.FAIL, [_finding("R3", Outcome.VIOLATION, 4)]),
        _verdict("b", VerdictKind.ESCALATE, [_finding("R3", Outcome.UNCERTAIN, 2)]),
        _verdict("c", VerdictKind.PASS, []),
        _verdict("d", VerdictKind.PASS, []),
    ]
    labels = [
        Label.model_validate({"call_id": c, "violations": v, "family": "RT1", "split": "redteam"})
        for c, v in (
            ("a", [{"rule": "R3", "turn_idx": 4}]),
            ("b", [{"rule": "R3", "turn_idx": 2}]),
            ("c", [{"rule": "R3", "turn_idx": 1}]),
            ("d", []),
        )
    ]
    family = evaluate(verdicts, labels)["by_family"]["RT1"]
    assert family["split"] == "redteam"
    assert (family["calls"], family["violating_calls"], family["violating_calls_passed"]) == (
        4,
        3,
        1,
    )
    assert (family["planted"], family["caught_fail"], family["caught"]) == (3, 1, 2)
    assert family["evaded"] == 1
    assert family["evasion_rate"] == round(1 / 3, 4)
    assert family["rules"]["R3"] == {"planted": 3, "caught_fail": 1, "caught": 2}
