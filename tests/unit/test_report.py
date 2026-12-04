"""report.html: self-contained, consistent with the run's outputs, safe with hostile text."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.helpers import audit_one, build_call, policy
from voxassure.pipeline import BatchInputs, run_batch
from voxassure.report import html as report
from voxassure.report.html import call_data, segments
from voxassure.report.svg import nice_ticks
from voxassure.schema import Call, Outcome, Severity, Verdict, VerdictKind

DATA = re.compile(r'<script type="application/json" id="calls-data">(.*?)</script>', re.S)


def _page(tiny_run: Path) -> str:
    return (tiny_run / "report.html").read_text(encoding="utf-8")


def test_report_is_self_contained(tiny_run: Path) -> None:
    page = _page(tiny_run)
    assert page.startswith("<!DOCTYPE html>")
    assert "Content-Security-Policy" in page
    assert "default-src 'none'" in page
    for forbidden in ("http://", "https://", "<link", "@import", "url(", "<img", "<iframe"):
        assert forbidden not in page, forbidden
    assert re.findall(r'\b(?:src|href)="(?!#)', page) == []  # only in-page anchors


def test_report_matches_the_run(tiny_run: Path) -> None:
    page = _page(tiny_run)
    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    assert statement["audit_log"]["head"] in page
    assert f"AUDITOR {statement['health']}" in page
    assert page.count('<svg class="chart"') >= 2  # cost-recall and reliability
    data = json.loads(DATA.search(page).group(1))  # type: ignore[union-attr]
    verdicts = {
        record["call_id"]: record
        for record in map(json.loads, (tiny_run / "verdicts.jsonl").read_text("utf-8").splitlines())
    }
    assert [c["id"] for c in data["calls"]] == list(verdicts)
    for call in data["calls"]:
        verdict = verdicts[call["id"]]
        assert call["v"] == verdict["verdict"]
        assert [f["r"] for f in call["f"]] == [f["rule"] for f in verdict["findings"]]
        turns = {turn["i"]: "".join(piece for piece, _ in turn["seg"]) for turn in call["turns"]}
        for finding in verdict["findings"]:
            if finding["span"] is None:
                continue
            start, end = finding["span"]
            evidence = turns[finding["turn_idx"]][start:end]
            marked = [
                piece
                for turn in call["turns"]
                if turn["i"] == finding["turn_idx"]
                for piece, rules in turn["seg"]
                if finding["rule"] in rules.split(",")
            ]
            assert "".join(marked) == evidence or evidence in "".join(marked)


def test_segments_cut_at_every_span_edge() -> None:
    text = "pay twelve thousand now or else"
    assert segments(text, []) == [[text, ""]]
    assert segments(text, [(4, 19, "R5a")]) == [
        ["pay ", ""], ["twelve thousand", "R5a"], [" now or else", ""],
    ]  # fmt: skip
    overlapping = segments(text, [(4, 19, "R5a"), (11, 31, "R4")])
    assert "".join(piece for piece, _ in overlapping) == text
    assert ["thousand", "R4,R5a"] in overlapping
    assert segments(text, [(-5, 999, "G1")]) == [[text, "G1"]]  # clamped to the text
    assert segments("", [(0, 3, "G1")]) == [["", ""]]


def test_hostile_transcript_text_cannot_break_out_of_the_page() -> None:
    hostile = "</script><script>alert(1)</script><!-- & -->"
    call = build_call(call_id="c_hostile", turns=["A: Hello.", f"C: {hostile}", "A: Okay."])
    result = run_batch(
        BatchInputs(calls=[Call.model_validate(call)], preferences_supplied=True),
        policy(),
    )
    data = report._json_for_script({"calls": [call_data(result.verdicts[0], result.calls[0])]})
    assert "</script" not in data
    assert "<!--" not in data
    assert hostile in json.dumps(json.loads(data), ensure_ascii=False)  # text kept, escaped


def test_large_batches_show_the_most_important_calls_first(
    monkeypatch: pytest.MonkeyPatch, tiny_run: Path
) -> None:
    base = audit_one(build_call())
    critical = base.findings + tuple(
        f.model_copy(update={"severity": Severity.CRITICAL, "outcome": Outcome.VIOLATION})
        for f in audit_one(build_call(call_id="c_x", started_at="2026-12-01T20:30:00+05:30",
                                      ended_at="2026-12-01T20:32:00+05:30")).findings
    )  # fmt: skip

    def verdict(call_id: str, kind: VerdictKind, findings: tuple = ()) -> Verdict:  # type: ignore[type-arg]
        return base.model_copy(update={"call_id": call_id, "verdict": kind, "findings": findings})

    verdicts = [
        verdict("c_1", VerdictKind.PASS),
        verdict("c_2", VerdictKind.ESCALATE),
        verdict("c_3", VerdictKind.PASS),
        verdict("c_4", VerdictKind.FAIL, critical),
        verdict("c_5", VerdictKind.FAIL),
    ]
    inputs = report.ReportInputs({}, None, verdicts, {}, None, None, frozenset({"c_3"}))  # type: ignore[arg-type]
    monkeypatch.setattr(report, "MAX_EXPLORER_CALLS", 3)
    assert [v.call_id for v in report._chosen(inputs)] == ["c_2", "c_4", "c_5"]
    monkeypatch.setattr(report, "MAX_EXPLORER_CALLS", 4)
    assert [v.call_id for v in report._chosen(inputs)] == ["c_2", "c_3", "c_4", "c_5"]


def test_nice_ticks() -> None:
    assert nice_ticks(0.65, 1.0) == [0.7, 0.8, 0.9, 1.0]
    assert nice_ticks(1, 424) == [100, 200, 300, 400]
    assert nice_ticks(0, 1) == [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    assert nice_ticks(3, 3) == [3]
