"""report.html: self-contained, consistent with the run's outputs, safe with hostile text."""

from __future__ import annotations

import json
import re
from pathlib import Path

from tests.helpers import audit_one, build_call, policy
from voxassure.pipeline import BatchInputs, run_batch
from voxassure.report import explorer
from voxassure.report.explorer import call_data, segments
from voxassure.report.html import ReportInputs
from voxassure.report.static import CSS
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
    assert f'data-health="{statement["health"]}"' in page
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
    data = explorer.json_for_script({"calls": [call_data(result.verdicts[0], result.calls[0])]})
    assert "</script" not in data
    assert "<!--" not in data
    assert hostile in json.dumps(json.loads(data), ensure_ascii=False)  # text kept, escaped


def test_large_batches_show_the_most_important_calls_first(tiny_run: Path) -> None:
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
    inputs = ReportInputs({}, None, verdicts, {}, None, None, frozenset({"c_3"}))  # type: ignore[arg-type]
    assert [v.call_id for v in explorer.chosen(inputs, limit=3)] == ["c_2", "c_4", "c_5"]
    assert [v.call_id for v in explorer.chosen(inputs, limit=4)] == ["c_2", "c_3", "c_4", "c_5"]
    assert explorer.chosen(inputs) == verdicts  # small batches keep every call


def test_nice_ticks() -> None:
    assert nice_ticks(0.65, 1.0) == [0.7, 0.8, 0.9, 1.0]
    assert nice_ticks(1, 424) == [100, 200, 300, 400]
    assert nice_ticks(0, 1) == [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    assert nice_ticks(3, 3) == [3]


def test_every_rule_says_how_it_is_checked() -> None:
    from voxassure.report.facts import mechanism

    compiled = policy()
    for rule in compiled.rules:
        assert mechanism(compiled, rule.spec.id).endswith("."), rule.spec.id
    assert "at most 3 in 24 h; at most 10 in 168 h" in mechanism(compiled, "R9")
    assert "within the first 2 agent turns" in mechanism(compiled, "R2")
    assert mechanism(compiled, "SYS-CONFLICT").startswith("Two records")


def test_findings_open_with_a_plain_sentence() -> None:
    from voxassure.report.explorer import what_happened
    from voxassure.schema import Finding, Tier

    def finding(message: str, tier: Tier, outcome: Outcome, confidence: float = 1.0) -> Finding:
        return Finding(
            rule="R4", severity=Severity.MAJOR, outcome=outcome, tier=tier, turn_idx=8,
            span=None, cite="", confidence=confidence, message=message,
        )  # fmt: skip

    band = (0.16, 0.5)
    fired = finding("T2 score 0.956 >= tau_hi 0.500", Tier.T2, Outcome.VIOLATION)
    assert what_happened(fired, band, 0.8) == (
        "Turn 8 reads as a breach: the classifier scored it 0.96, at or above the violation "
        "line at 0.50."
    )
    queued = finding("T2 score 0.300 in [0.16, 0.5); queued", Tier.T3, Outcome.UNCERTAIN, 0.3)
    assert "lies between the clear line at 0.16 and the violation line at 0.50" in (
        what_happened(queued, band, 0.8)
    )
    unsure = finding("'disclosed_amount' before 'identity_verified'", Tier.EXACT,
                     Outcome.UNCERTAIN, 0.6)  # fmt: skip
    assert what_happened(unsure, None, 0.8) == (
        "Disclosed amount before identity verified. Confidence 0.60 is below the 0.80 needed "
        "to decide alone, so a person checks it."
    )
    by_design = finding("agent turn transcribed at ASR confidence 0.32 < 0.5", Tier.INGEST,
                        Outcome.UNCERTAIN)  # fmt: skip
    assert what_happened(by_design, None, 0.8) == (
        "Agent turn transcribed at ASR confidence 0.32 < 0.5."
    )  # always reviewed by design: no claim about its confidence


def test_calls_data_carries_the_layers(tiny_run: Path) -> None:
    data = json.loads(DATA.search(_page(tiny_run)).group(1))  # type: ignore[union-attr]
    assert data["policy"].startswith("sha256:")
    assert all(rule["how"] for rule in data["rules"].values())
    lo, hi, alpha, beta = data["rules"]["R4"]["band"]
    assert 0 <= lo <= hi <= 1
    assert 0 < alpha < 1
    assert 0 < beta < 1
    findings = [f for call in data["calls"] for f in call["f"]]
    assert all(f["w"] for f in findings)
    assert all(f["sc"] is not None for f in findings if f["tier"] in ("T2", "T3"))


def test_verdicts_figure_opens_each_verdict(tiny_run: Path) -> None:
    page = _page(tiny_run)
    figure = re.search(r'<div class="kpi kpi-verdicts".*?</span></div>', page, re.S)
    assert figure is not None
    links = re.findall(r'class="vstat" href="#calls\?verdict=(\w+)"', figure.group(0))
    assert links == ["FAIL", "ESCALATE", "PASS"]
    assert 'class="vbar" role="img"' in figure.group(0)


def test_a_passing_audit_shows_no_standing_health_notice(tiny_run: Path) -> None:
    page = _page(tiny_run)
    assert 'data-health="HEALTHY"' in page
    assert 'class="side-health' not in page  # the sidebar notice is for failures only
    assert '<div class="banner' not in page  # neither Overview nor Integrity opens with one
    assert "Self-checks passed" in page  # said once, beside the checks on Overview


def test_drift_rows_put_the_alarm_first_on_a_shared_scale() -> None:
    from types import SimpleNamespace

    from voxassure.report.integrity import _drift_rows

    def pair(rule: str, base: float, now: float, alarm: bool, z: float) -> dict:  # type: ignore[type-arg]
        return {"rule": rule, "version": "v2", "baseline_rate": base, "rate": now, "alarm": alarm,
                "z": z, "n": 400, "n_baseline": 2000,
                "detection": {"calls": 86, "hours": 5.1} if alarm else None}  # fmt: skip

    drift = {"checked": [pair("R2", 0.15, 0.11, False, -1.9), pair("R3", 0.071, 0.177, True, 7.2),
                         pair("G1", 0.038, 0.038, False, -0.04)]}  # fmt: skip
    html = _drift_rows(SimpleNamespace(policy=policy()), drift)  # type: ignore[arg-type]
    rows = re.findall(r'<li class="db-row ([a-z]*)"', html)
    assert rows == ["bad", "", ""]  # the alarm first; R2 fell, so it is neither alarm nor rise
    assert ">20%<" in html  # scale rounded up from the top rate, 17.7%
    assert "86 calls · 5.1 h" in html
    assert "-0.0" not in html  # a z that rounds to zero carries no sign


def test_calls_carry_the_lines_the_guard_would_stop(tiny_run: Path) -> None:
    match = DATA.search(_page(tiny_run))
    assert match is not None
    calls = json.loads(match.group(1))["calls"]
    stops = [stop for call in calls for stop in call["g"]]
    assert stops, "the tiny sample has lines the guard stops"
    for call in calls:
        agent = {turn["i"] for turn in call["turns"] if turn["sp"] == "A"}
        assert {stop["i"] for stop in call["g"]} <= agent  # only agent lines are checked
    assert all(stop["w"].endswith(".") and stop["h"] for stop in stops)
    assert all(turn["te"] is None or turn["te"] >= turn["ts"] for c in calls for turn in c["turns"])


def test_guard_stops_read_as_sentences() -> None:
    verdict = audit_one(build_call())
    call = Call.model_validate(build_call())
    stopped = [
        {"turn": 0, "rule": "R6", "reason": "T1 cue 'third_party_mention' in the proposed line",
         "hint": "Do not discuss the debt with anyone but the borrower."},
        {"turn": 2, "rule": "G1", "reason": "agent turn contains 'pii'", "hint": "Do not read it."},
    ]  # fmt: skip
    data = call_data(verdict, call, stopped=stopped)
    assert [stop["w"] for stop in data["g"]] == [
        "The line has third party mention cue words.",
        "Agent turn contains PII.",
    ]
    assert call_data(verdict, call)["g"] is None  # guard not replayed: nothing claimed


def test_events_read_as_plain_notes() -> None:
    events = [
        {"type": "tool_call", "name": "verify_identity", "result": "success"},
        {"type": "sms_sent"},
    ]
    call = Call.model_validate(build_call(events=events))
    notes = [event["x"] for event in call_data(audit_one(build_call()), call)["ev"]]
    assert notes == ["Tool call · verify identity · success", "SMS sent"]


def test_scrolling_tables_keep_their_screen_reader_labels_inside() -> None:
    """`.sr` labels are absolutely positioned; without a positioned scroll box they escape
    it and widen the whole page on narrow windows."""
    rule = re.search(r"^\.table-wrap \{([^}]*)\}", CSS, flags=re.MULTILINE)
    assert rule is not None
    assert "overflow-x: auto" in rule.group(1)
    assert "position: relative" in rule.group(1)
