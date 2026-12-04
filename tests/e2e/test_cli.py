import json
from pathlib import Path

import pytest

from voxassure.cli import main


def test_run_writes_statement_on_sample(
    small_sample: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", "--input", str(small_sample), "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "ASSURANCE STATEMENT" in printed
    statement = json.loads((tmp_path / "assurance.json").read_text(encoding="utf-8"))
    assert statement["calls_audited"] >= 1
    assert "Fuzzy rules (n=3):" in printed
    assert "Escalated to review:" in printed
    assert statement["fuzzy"]["judge"] == "human-queue"
    assert set(statement["fuzzy"]["rules"]) == {"R4", "R5b", "R6"}
    assert statement["review"]["judge_requests"] >= statement["verdicts"]["ESCALATE"] // 2
    assert statement["recall_summary"]["fuzzy"]["planted"] > 0


def test_malformed_lines_are_reported_not_fatal(tmp_path: Path) -> None:
    inp = tmp_path / "in"
    inp.mkdir()
    good = {"call_id": "c1", "turns": []}
    (inp / "calls.jsonl").write_text(
        json.dumps(good) + "\n{not json\n" + json.dumps({"call_id": ""}) + "\n\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["run", "--input", str(inp), "--out", str(out)]) == 0
    statement = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    assert statement["calls_audited"] == 1
    assert statement["ingest"]["errors"] == 2


def test_recorded_judge_decides_band_turns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.helpers import CLEAN_TURNS, build_call

    turns = list(CLEAN_TURNS)
    turns[6] = "A: Hum baad mein baat karenge. For any complaint contact our grievance officer."
    inp = tmp_path / "in"
    inp.mkdir()
    (inp / "calls.jsonl").write_text(json.dumps(build_call(turns=turns)) + "\n", "utf-8")
    first = tmp_path / "first"
    assert main(["run", "--input", str(inp), "--out", str(first)]) == 0
    verdict = json.loads((first / "verdicts.jsonl").read_text(encoding="utf-8"))
    band = [f for f in verdict["findings"] if f["tier"] == "T3"]
    assert band, "the turn should fall in a review band"
    decisions = tmp_path / "decisions.jsonl"
    decisions.write_text(
        "".join(
            json.dumps({"call_id": "c_golden", "turn_idx": f["turn_idx"], "rule": f["rule"],
                        "decision": "clear", "confidence": 1.0}) + "\n"
            for f in band
        ),
        encoding="utf-8",
    )  # fmt: skip
    second = tmp_path / "second"
    args = ["run", "--input", str(inp), "--out", str(second), "--judge-recorded", str(decisions)]
    assert main(args) == 0
    assert "judge: recorded" in capsys.readouterr().out
    verdict = json.loads((second / "verdicts.jsonl").read_text(encoding="utf-8"))
    assert not [f for f in verdict["findings"] if f["tier"] == "T3"]
