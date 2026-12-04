import json
from pathlib import Path

import pytest

from voxassure.cli import main


def test_run_writes_statement_on_sample(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--input", "data/sample", "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "ASSURANCE STATEMENT" in printed
    statement = json.loads((tmp_path / "assurance.json").read_text(encoding="utf-8"))
    assert statement["calls_audited"] >= 1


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
