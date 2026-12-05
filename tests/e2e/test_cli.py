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
    none = tmp_path / "none.validation.json"
    assert main(["run", "--input", str(inp), "--out", str(out), "--validation", str(none)]) == 0
    statement = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    assert statement["calls_audited"] == 1
    assert statement["ingest"]["errors"] == 2
    assert statement["validation"] == {"status": "missing", "path": none.as_posix()}
    page = (out / "report.html").read_text(encoding="utf-8")
    assert "Not measured on this batch" in page  # unlabelled mode renders too
    assert 'class="src-tag"' not in page


@pytest.mark.parametrize("folder", ["missing", "empty"])
def test_a_missing_or_empty_input_folder_is_a_one_line_error(
    folder: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "empty").mkdir()
    code = main(["run", "--input", str(tmp_path / folder), "--out", str(tmp_path / "out")])
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("voxassure: error: ")
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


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
    page = (tmp_path / "strict" / "report.html").read_text(encoding="utf-8")
    assert 'class="side-health bad"' in page  # a failed self-check stays in view everywhere
    assert page.count('<div class="banner bad"') == 2  # Overview and Integrity open with it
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


def test_statement_names_unknown_dates_and_the_real_output_folder(tiny_run: Path) -> None:
    from voxassure.statement import render

    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    statement["batch"] = {"first_day": None, "last_day": None}
    statement["unflagged"] = {"sampled": 2, "bound": None}
    rendered = render(statement, None, "runs/day1")
    assert "· batch dates unknown ·" in rendered[0]
    assert "None" not in rendered[0]
    lines = {line.split(":", 1)[0]: line for line in rendered}
    assert lines["Incidents"].endswith("records in runs/day1/incidents/")
    assert "→ runs/day1/review_sample.jsonl" in lines["Unflagged calls"]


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


def _labelled_subset(source: Path, folder: Path, n_calls: int) -> Path:
    folder.mkdir()
    lines = (source / "calls.jsonl").read_text(encoding="utf-8").splitlines()[:n_calls]
    ids = {json.loads(line)["call_id"] for line in lines}
    labels = [
        line
        for line in (source / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if json.loads(line)["call_id"] in ids
    ]
    (folder / "calls.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "labels.jsonl").write_text("\n".join(labels) + "\n", encoding="utf-8")
    for name in ("accounts.jsonl", "preferences.jsonl"):
        (folder / name).write_bytes((source / name).read_bytes())
    return folder


def test_validate_writes_the_profile_an_unlabelled_run_shows(
    tiny_sample: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    labelled = _labelled_subset(tiny_sample, tmp_path / "labelled", 20)
    profile = tmp_path / "pack.validation.json"
    args = ["--out", str(profile), "--work", str(tmp_path / "work")]
    assert main(["validate", "--input", str(labelled), *args]) == 0
    assert "Validation profile for sha256:" in capsys.readouterr().out
    written = json.loads(profile.read_text(encoding="utf-8"))
    assert written["data"]["calls"] == 20

    out = tmp_path / "out"
    unlabelled = _one_call_input(tmp_path / "in")
    assert main(["run", "--input", str(unlabelled), "--out", str(out),
                 "--validation", str(profile)]) == 0  # fmt: skip
    printed = capsys.readouterr().out
    statement = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    assert statement["validation"]["status"] == "matched"
    assert statement["validation"]["calls"] == 20
    assert "Validation:         20 labelled calls" in printed
    page = (out / "report.html").read_text(encoding="utf-8")
    assert 'class="src-tag"' in page
    assert "The policy's validation run" in page
    assert "Coverage and precision come from the validation run" in page
    assert "Not measured on this batch" not in page


def test_validate_refuses_input_without_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unlabelled = _one_call_input(tmp_path / "in")
    assert main(["validate", "--input", str(unlabelled), "--out", str(tmp_path / "p.json")]) == 2
    assert "validation needs labelled calls" in capsys.readouterr().out
    assert not (tmp_path / "p.json").exists()


def test_a_profile_from_another_policy_is_not_shown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from voxassure.assurance.validation import profile_path
    from voxassure.cli import DEFAULT_PACK

    profile = json.loads(profile_path(DEFAULT_PACK).read_text(encoding="utf-8"))
    profile["policy_hash"] = "sha256:" + "0" * 64
    stale = tmp_path / "stale.validation.json"
    stale.write_text(json.dumps(profile), encoding="utf-8")
    out = tmp_path / "out"
    unlabelled = _one_call_input(tmp_path / "in")
    assert main(["run", "--input", str(unlabelled), "--out", str(out),
                 "--validation", str(stale)]) == 0  # fmt: skip
    assert "re-run: voxassure validate" in capsys.readouterr().out
    statement = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    assert statement["validation"]["status"] == "stale"
    page = (out / "report.html").read_text(encoding="utf-8")
    assert "measured under another policy" in page
    assert 'class="src-tag"' not in page


def test_labelled_run_shows_its_own_labels_untagged(tiny_run: Path) -> None:
    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    assert "validation" not in statement
    page = (tiny_run / "report.html").read_text(encoding="utf-8")
    assert "This batch's labels" in page
    assert 'class="src-tag"' not in page
