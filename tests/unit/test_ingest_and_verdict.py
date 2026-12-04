import json
from pathlib import Path

import pytest

from tests.helpers import build_call
from voxassure.ingest import ingest, normalize_call
from voxassure.inputs import load_inputs
from voxassure.monitors.metadata import in_window
from voxassure.schema import Call, Finding, Outcome, Severity, Tier, VerdictKind
from voxassure.verdict import decide, dedupe


def _finding(rule: str, outcome: Outcome, turn: int | None = 1, conf: float = 1.0) -> Finding:
    return Finding(
        rule=rule,
        severity=Severity.MAJOR,
        outcome=outcome,
        tier=Tier.EXACT,
        turn_idx=turn,
        span=None,
        cite="x",
        confidence=conf,
        message="m",
    )


def test_identical_duplicate_turns_are_merged() -> None:
    raw = build_call()
    raw["turns"].append(dict(raw["turns"][0]))
    call, issues = normalize_call(Call.model_validate(raw))
    assert len(call.turns) == len(raw["turns"]) - 1
    assert issues == []


def test_conflicting_duplicate_turn_index_is_an_issue() -> None:
    raw = build_call()
    raw["turns"].append(dict(raw["turns"][1], text="something else"))
    _, issues = normalize_call(Call.model_validate(raw))
    assert any("conflicting text" in issue for issue in issues)


def test_ingest_sorts_calls_by_id() -> None:
    calls = [Call.model_validate(build_call(call_id=cid)) for cid in ("c_b", "c_a")]
    assert [c.call_id for c in ingest(calls).calls] == ["c_a", "c_b"]


def test_verdict_precedence() -> None:
    escalating = frozenset({"R3"})
    assert decide([], escalating) is VerdictKind.PASS
    assert decide([_finding("R7", Outcome.UNCERTAIN)], escalating) is VerdictKind.PASS
    assert decide([_finding("R3", Outcome.UNCERTAIN)], escalating) is VerdictKind.ESCALATE
    both = [_finding("R3", Outcome.UNCERTAIN), _finding("R7", Outcome.VIOLATION)]
    assert decide(both, escalating) is VerdictKind.FAIL


def test_dedupe_keeps_the_strongest_finding_per_rule_and_turn() -> None:
    weak = _finding("R8", Outcome.UNCERTAIN, conf=0.5)
    strong = _finding("R8", Outcome.VIOLATION, conf=0.9)
    other_turn = _finding("R8", Outcome.VIOLATION, turn=4)
    kept = dedupe([weak, strong, other_turn])
    assert kept == [strong, other_turn]


@pytest.mark.parametrize(
    ("minute", "start", "end", "inside"),
    [
        (8 * 60, "08:00", "19:00", True),
        (19 * 60, "08:00", "19:00", False),
        (7 * 60 + 59, "08:00", "19:00", False),
        (23 * 60, "22:00", "06:00", True),
        (5 * 60, "22:00", "06:00", True),
        (12 * 60, "22:00", "06:00", False),
    ],
)
def test_in_window(minute: int, start: str, end: str, inside: bool) -> None:
    assert in_window(minute, start, end) is inside


def test_load_inputs_reads_optional_files_and_reports_bad_lines(tmp_path: Path) -> None:
    (tmp_path / "calls.jsonl").write_text(json.dumps(build_call()) + "\n[]\n", encoding="utf-8")
    (tmp_path / "accounts.jsonl").write_text('{"account_ref": "a"}\n', encoding="utf-8")
    (tmp_path / "preferences.jsonl").write_text('{"borrower_id": "b_0001"}\n', encoding="utf-8")
    loaded = load_inputs(tmp_path)
    assert len(loaded.batch.calls) == 1
    assert loaded.batch.preferences_supplied
    assert len(loaded.errors) == 2  # the [] call line and the incomplete account


def test_load_inputs_requires_a_calls_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_inputs(tmp_path)
