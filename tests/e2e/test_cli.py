import json
from pathlib import Path

import pytest

from voxassure.cli import main


def test_run_writes_statement_on_sample(
    tiny_sample: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", "--input", str(tiny_sample), "--out", str(tmp_path), "--strict"]) == 0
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
    page = (out / "report.html").read_text(encoding="utf-8")
    assert "Not measured on this batch" in page  # unlabelled mode renders too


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


def _one_call_input(folder: Path) -> Path:
    from tests.helpers import BASE_ACCOUNT, build_call

    folder.mkdir()
    (folder / "calls.jsonl").write_text(json.dumps(build_call()) + "\n", encoding="utf-8")
    (folder / "accounts.jsonl").write_text(json.dumps(BASE_ACCOUNT) + "\n", encoding="utf-8")
    (folder / "preferences.jsonl").write_text("", encoding="utf-8")
    return folder


def test_strict_exits_3_when_the_auditor_misses_a_canary(tmp_path: Path) -> None:
    """A pack whose R3 monitor was lost (rule listed, nothing checks it): the R3 canary is
    missed, the auditor is DEGRADED, and --strict turns that into exit code 3."""
    from dataclasses import replace

    from tests.helpers import policy
    from voxassure.runner import EXIT_DEGRADED, RunOptions, run
    from voxassure.statement import render

    real = policy()
    broken = replace(
        real,
        rules=tuple(replace(r, monitor=None) if r.spec.id == "R3" else r for r in real.rules),
    )
    inp = _one_call_input(tmp_path / "in")
    outcome = run(RunOptions(inp, tmp_path / "strict", strict=True), broken)
    assert outcome.exit_code == EXIT_DEGRADED == 3
    assert outcome.statement["health"] == "DEGRADED"
    assert outcome.statement["canaries"]["missed_rules"] == ["R3"]
    line = next(line for line in render(outcome.statement, None) if line.startswith("Canaries:"))
    assert line.endswith("→ AUDITOR DEGRADED · missed: R3")
    assert run(RunOptions(inp, tmp_path / "lenient"), broken).exit_code == 0
    assert main(["run", "--input", str(inp), "--out", str(tmp_path / "ok"), "--strict"]) == 0


def test_gen_canary_set_is_labelled_and_caught(tmp_path: Path) -> None:
    out = tmp_path / "canary"
    assert main(["gen", "--families", "canary", "--seed", "7", "--out", str(out)]) == 0
    labels = [json.loads(line) for line in (out / "labels.jsonl").read_text("utf-8").splitlines()]
    assert len(labels) == 18
    assert all(label["is_canary"] and label["split"] == "canary" for label in labels)
    audited = tmp_path / "audited"
    assert main(["run", "--input", str(out), "--out", str(audited), "--no-canaries"]) == 0
    verdicts = {
        record["call_id"]: {finding["rule"] for finding in record["findings"]}
        for record in map(json.loads, (audited / "verdicts.jsonl").read_text("utf-8").splitlines())
    }
    missed = [
        (label["call_id"], violation["rule"])
        for label in labels
        for violation in label["violations"]
        if violation["rule"] not in verdicts[label["call_id"]]
    ]
    assert missed == []


def test_statement_reports_the_assurance_layer(tiny_run: Path) -> None:
    from voxassure.statement import render

    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    metrics = json.loads((tiny_run / "metrics.json").read_text(encoding="utf-8"))
    lines = {line.split(":", 1)[0]: line for line in render(statement, metrics)}
    assert lines["Canaries"].endswith("→ AUDITOR HEALTHY")
    assert "true violation rate ≤" in lines["Unflagged calls"]
    assert lines["Drift"].startswith("Drift:              none")
    assert lines["Incidents"].endswith("critical-violation records in out/incidents/")
    assert statement["incidents"] == len(list((tiny_run / "incidents").iterdir()))
    assert f"{statement['audit_log']['records']} records" in lines["Audit log"]
    sample = (tiny_run / "review_sample.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(sample) == statement["unflagged"]["sampled"] == statement["verdicts"]["PASS"]


def test_eval_rescores_a_finished_run(
    tiny_run: Path, tiny_sample: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "verdicts.jsonl").write_bytes((tiny_run / "verdicts.jsonl").read_bytes())
    assert main(["eval", "--out", str(out), "--labels", str(tiny_sample / "labels.jsonl")]) == 0
    assert (out / "metrics.json").read_bytes() == (tiny_run / "metrics.json").read_bytes()
    assert "Per-rule recall" in capsys.readouterr().out

    (out / "verdicts.jsonl").write_text("not json\n", encoding="utf-8")
    assert main(["eval", "--out", str(out), "--labels", str(tiny_sample / "labels.jsonl")]) == 1


def test_explain_shows_findings_with_marked_evidence(
    tiny_run: Path, tiny_sample: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verdicts = [
        json.loads(line)
        for line in (tiny_run / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    spanned = next(v for v in verdicts if any(f["span"] for f in v["findings"]))
    passed = next(v for v in verdicts if v["verdict"] == "PASS")
    capsys.readouterr()
    args = ["--out", str(tiny_run), "--input", str(tiny_sample)]
    assert main(["explain", spanned["call_id"], *args]) == 0
    shown = capsys.readouterr().out
    assert shown.startswith(f"{spanned['call_id']}: {spanned['verdict']}")
    finding = next(f for f in spanned["findings"] if f["span"])
    assert f"{finding['rule']} {finding['outcome'].upper()}" in shown
    assert finding["cite"] in shown
    assert "[[" in shown
    assert "]]" in shown
    assert main(["explain", passed["call_id"], "--out", str(tiny_run)]) == 0
    assert "no findings" in capsys.readouterr().out
    assert main(["explain", "c_missing", "--out", str(tiny_run)]) == 1
