"""report.html: one run's results as a single self-contained page.

Sections: the assurance statement; per-rule results by data split; the fuzzy cascade
(thresholds, cost-recall curve, reliability diagram, alpha against the achieved miss
rate); the assurance layer (health, canaries, unflagged-call bound, drift with its CUSUM,
incidents, audit log); and a call explorer that replays each call with the evidence of
every finding highlighted next to its citation.

No external assets and no network: inline CSS, inline SVG, a small vanilla script, the
call data as JSON inside the page, and a Content-Security-Policy that forbids loading
anything. Transcripts are the redacted ones the auditor saw (I5). The page has no clock
time in it, so the same run writes the same bytes (I2).
"""

from __future__ import annotations

import itertools
import json
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from voxassure.assurance.drift import CUSUM_THRESHOLD, cusum_path
from voxassure.fuzzy.curves import achieved_miss, calibration_turns, cost_recall, reliability
from voxassure.policy.compiler import CompiledPolicy
from voxassure.policy.dsl import FuzzyRule, WindowCountRule
from voxassure.report.static import CSS, JS
from voxassure.report.svg import (
    Axes,
    Guide,
    Marker,
    Series,
    legend,
    line_chart,
    nice_ticks,
    percent,
)
from voxassure.schema import Call, Outcome, Severity, Speaker, Tier, Verdict, VerdictKind
from voxassure.statement import SPLIT_NAMES, SPLIT_ORDER, pct, render

MAX_EXPLORER_CALLS = 3000
MAX_DRIFT_CHARTS = 4
CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"


@dataclass(frozen=True)
class ReportInputs:
    statement: dict[str, Any]
    metrics: dict[str, Any] | None
    verdicts: list[Verdict]
    calls: dict[str, Call]  # redacted business calls, by id
    policy: CompiledPolicy
    canaries: dict[str, Any] | None  # canary_report(), with its rows
    review_ids: frozenset[str]


def write_report(path: Path, inputs: ReportInputs) -> None:
    path.write_text(render_report(inputs), encoding="utf-8", newline="\n")


def render_report(r: ReportInputs) -> str:
    batch = r.statement["batch"]
    title = f"VoxAssure report · {batch['first_day']}..{batch['last_day']}"
    body = "".join([_header(r), _statement(r), _rules(r), _cascade(r), _assurance(r), _explorer(r)])
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body>"
        f"{body}{_footer(r)}<script>{JS}</script></body></html>\n"
    )


# --- small helpers ------------------------------------------------------------------------


def _p(value: object) -> str:
    return pct(value).strip()


def _ci(interval: object) -> str:
    if not isinstance(interval, list):
        return ""
    return f" [{interval[0] * 100:.1f}, {interval[1] * 100:.1f}]"


def _layer(policy: CompiledPolicy, rule_id: str) -> str:
    compiled = policy.rule(rule_id)
    if compiled is None:
        return "not in pack"
    if isinstance(compiled.spec, FuzzyRule):
        return "fuzzy (T1→T2→T3)"
    if isinstance(compiled.spec, WindowCountRule):
        return "exact, cross-call"
    return "exact"


def _table(headers: list[str], rows: list[list[str]], numeric: set[int] | None = None) -> str:
    """A table from already-escaped cell HTML."""
    numeric = numeric or set()
    head = "".join(
        f'<th class="num">{h}</th>' if i in numeric else f"<th>{h}</th>"
        for i, h in enumerate(headers)
    )
    body = "".join(
        "<tr>"
        + "".join(
            f'<td class="num">{cell}</td>' if i in numeric else f"<td>{cell}</td>"
            for i, cell in enumerate(row)
        )
        + "</tr>"
        for row in rows
    )
    return f'<div class="wide"><table><tr>{head}</tr>{body}</table></div>'


# --- header and statement -------------------------------------------------------------------


def _header(r: ReportInputs) -> str:
    s = r.statement
    policy = s["policy"]
    health = s["health"]
    return (
        "<header><h1>VoxAssure assurance report</h1>"
        f'<p class="lead">Batch {escape(str(s["batch"]["first_day"]))} to '
        f"{escape(str(s['batch']['last_day']))} · {s['calls_audited']} calls · pack "
        f"{escape(policy['pack'])}@{escape(policy['version'])} "
        f'<span class="mono">{escape(policy["hash"][:23])}…</span> · auditor '
        f"{escape(s['auditor_version'])} · "
        f'<span class="health {escape(health)}">AUDITOR {escape(health)}</span></p>'
        '<nav><a href="#statement">Statement</a><a href="#rules">Rules</a>'
        '<a href="#cascade">Fuzzy cascade</a><a href="#assurance">Assurance</a>'
        '<a href="#explorer">Call explorer</a></nav></header><main>'
    )


def _statement(r: ReportInputs) -> str:
    lines = render(r.statement, None)
    return (
        '<h2 id="statement">Assurance statement</h2>'
        f'<pre class="statement">{escape(chr(10).join(lines))}</pre>'
        '<p class="muted">PASS: no rule broken. FAIL: a violation found. ESCALATE: the auditor '
        "could not decide (low ASR confidence on evidence, missing inputs, or a turn in the "
        "fuzzy review band), so a person reviews the call. ESCALATE counts as caught for "
        "recall and as cost for precision; both operating points are shown below.</p>"
    )


# --- per-rule results ---------------------------------------------------------------------


def _rule_order(r: ReportInputs) -> list[str]:
    in_pack = [compiled.spec.id for compiled in r.policy.rules]
    extra = sorted(set((r.metrics or {}).get("rules", {})) - set(in_pack))
    return in_pack + extra


def _rules(r: ReportInputs) -> str:
    if r.metrics is None:
        return _rules_unlabelled(r)
    metrics = r.metrics["rules"]
    splits = [s for s in (*SPLIT_ORDER, "all") if any(s in v for v in metrics.values())]
    options = "".join(
        f'<option value="{s}"{" selected" if s == "all" else ""}>'
        f"{escape(SPLIT_NAMES.get(s, s))}</option>"
        for s in splits
    )
    headers = [
        "Rule", "Title", "Layer", "Severity", "Cite", "Planted",
        "FAIL recall", "FAIL precision [95% CI]", "FAIL F1", "FAIL TP/FP/FN/TN",
        "FAIL+ESC recall [95% CI]", "FAIL+ESC precision", "FAIL+ESC TP/FP/FN/TN",
    ]  # fmt: skip
    rows = []
    for rule in _rule_order(r):
        compiled = r.policy.rule(rule)
        title = escape(compiled.spec.title) if compiled else ""
        severity = compiled.spec.severity.value if compiled else ""
        cite = escape(compiled.spec.cite) if compiled else ""
        for split in splits:
            scores = metrics.get(rule, {}).get(split)
            if scores is None:
                continue
            fail, either = scores["fail"], scores["fail_or_escalate"]
            rows.append(
                f'<tr data-split="{split}"><td><strong>{escape(rule)}</strong></td>'
                f"<td>{title}</td><td>{escape(_layer(r.policy, rule))}</td><td>{severity}</td>"
                f'<td class="mono">{cite}</td>'
                f'<td class="num">{fail["tp"] + fail["fn"]}</td>'
                f'<td class="num">{_p(fail["recall"])}</td>'
                f'<td class="num">{_p(fail["precision"])}{_ci(fail["precision_ci95"])}</td>'
                f'<td class="num">{_p(fail["f1"])}</td>'
                f'<td class="num mono">{fail["tp"]}/{fail["fp"]}/{fail["fn"]}/{fail["tn"]}</td>'
                f'<td class="num">{_p(either["recall"])}{_ci(either["recall_ci95"])}</td>'
                f'<td class="num">{_p(either["precision"])}</td>'
                f'<td class="num mono">{either["tp"]}/{either["fp"]}/{either["fn"]}/'
                f"{either['tn']}</td></tr>"
            )
    head = "".join(f"<th>{h}</th>" for h in headers)
    unevaluated = r.metrics.get("unevaluated_rules") or []
    note = (
        f'<p class="warn">Labelled but not in this pack: {escape(", ".join(unevaluated))}</p>'
        if unevaluated
        else ""
    )
    return (
        '<h2 id="rules">Per-rule results</h2>'
        '<p class="lead">Scored per (call, rule) on labelled calls where the rule applies. '
        "Wilson 95% intervals. Held-out and red-team families were never used to build or "
        "tune anything, so the dev to held-out difference is the generalisation gap.</p>"
        f'<div class="filters"><label>Data split <select id="split">{options}</select>'
        "</label></div>"
        f'<div class="wide"><table><tr>{head}</tr>{"".join(rows)}</table></div>{note}'
        + _generalisation(r)
    )


def _generalisation(r: ReportInputs) -> str:
    summary = r.statement.get("recall_summary")
    if not summary:
        return ""
    rows = []
    for split, pooled in summary["by_split"].items():
        cells = [escape(SPLIT_NAMES.get(split, split))]
        for layer in ("exact", "fuzzy"):
            part = pooled[layer]
            cells += [
                f"{part['caught']}/{part['planted']}",
                _p(part["recall_caught"]),
                _p(part["recall_caught_wilson95_low"]),
            ]
        rows.append(cells)
    headers = [
        "Split", "Exact caught", "Exact recall", "Exact 95% low",
        "Fuzzy caught", "Fuzzy recall", "Fuzzy 95% low",
    ]  # fmt: skip
    return "<h3>Generalisation: caught (FAIL or ESCALATE) by data split</h3>" + _table(
        headers, rows, numeric={1, 2, 3, 4, 5, 6}
    )


def _rules_unlabelled(r: ReportInputs) -> str:
    rows = []
    for rule in _rule_order(r):
        evaluated = violation = uncertain = 0
        for verdict in r.verdicts:
            if rule in verdict.rules_evaluated:
                evaluated += 1
            outcomes = {f.outcome for f in verdict.findings if f.rule == rule}
            violation += Outcome.VIOLATION in outcomes
            uncertain += Outcome.UNCERTAIN in outcomes and Outcome.VIOLATION not in outcomes
        compiled = r.policy.rule(rule)
        rows.append(
            [
                f"<strong>{escape(rule)}</strong>",
                escape(compiled.spec.title) if compiled else "",
                escape(_layer(r.policy, rule)),
                str(evaluated),
                str(violation),
                str(uncertain),
            ]
        )
    return (
        '<h2 id="rules">Per-rule results</h2>'
        '<p class="lead">No labels with this batch, so recall and precision are not measured; '
        "these are the auditor's findings per rule.</p>"
        + _table(
            [
                "Rule",
                "Title",
                "Layer",
                "Calls evaluated",
                "Calls with a violation",
                "Calls uncertain only",
            ],
            rows,
            numeric={3, 4, 5},
        )
    )


# --- fuzzy cascade ------------------------------------------------------------------------


def _fuzzy_t3_share(r: ReportInputs) -> float | None:
    fuzzy = {rule.id for rule in r.policy.fuzzy_rules}
    applicable = [v for v in r.verdicts if fuzzy & set(v.rules_evaluated)]
    if not applicable:
        return None
    reviewed = sum(1 for v in applicable if any(f.tier is Tier.T3 for f in v.findings))
    return reviewed / len(applicable)


def _cascade(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    rules = r.policy.fuzzy_rules
    if cascade is None or not rules:
        return (
            '<h2 id="cascade">Fuzzy cascade</h2><p class="muted">No fuzzy rules in this pack.</p>'
        )
    models = cascade.models
    threshold_rows = [
        [
            f"<strong>{escape(rule.id)}</strong>",
            escape(rule.title),
            f"{rule.alpha:g}",
            f"{rule.beta:g}",
            f"{models[rule.id].clear_below:.4f}",
            f"{models[rule.id].fail_at:.4f}",
            f"{models[rule.id].calibration_positives} / {models[rule.id].calibration_negatives}",
        ]
        for rule in rules
    ]
    curve = cost_recall(cascade, rules, calibration_turns(cascade, rules))
    review = r.statement["review"]
    return (
        '<h2 id="cascade">Fuzzy cascade</h2>'
        '<p class="lead">T1 lexical cues feed T2, a logistic-regression classifier per rule; '
        "turns scoring below the clear threshold pass, at or above the fail threshold fail, "
        "and the band between goes to T3 (by default a human review queue). The clear "
        "threshold is split-conformal on out-of-family calibration positives: under "
        "exchangeability at most alpha of new violations score below it. New phrasing breaks "
        "exchangeability; canaries and drift alarms are the backstop.</p>"
        + _table(
            [
                "Rule",
                "Title",
                "alpha",
                "beta",
                "Clear below (tau_lo)",
                "Fail at (tau_hi)",
                "Calibration positives / negatives",
            ],
            threshold_rows,
            numeric={2, 3, 4, 5},
        )
        + '<div class="charts">'
        + _cost_recall_chart(r, curve)
        + _reliability_chart(r)
        + "</div>"
        + _curve_table(curve, rules)
        + _miss_table(r)
        + f'<p class="muted">This batch: {review["judge_requests"]} turns sent to T3 '
        f"({escape(r.statement['fuzzy']['judge'])} judge); "
        f"{review['escalated_share'] * 100:.1f}% of calls ended ESCALATE; estimated judge "
        f"tokens per day at {review['judge_tokens_per_day_estimate']['calls_per_day']:,} "
        f"calls: {review['judge_tokens_per_day_estimate']['tokens']:,} "
        f"({escape(review['judge_tokens_per_day_estimate']['method'])}).</p>"
    )


def _cost_recall_chart(r: ReportInputs, curve: list[dict[str, Any]]) -> str:
    alphas = {rule.alpha for rule in r.policy.fuzzy_rules}
    usable = [p for p in curve if p["recall"] is not None]
    points = [(p["t3_call_share"], p["recall"]) for p in usable]
    # One label per position (several alphas can give the same point); none on the
    # operating point, which gets its own marker.
    names: dict[tuple[float, float], list[str]] = {}
    for p in usable:
        if p["alpha"] not in alphas:
            names.setdefault((p["t3_call_share"], p["recall"]), []).append(f"{p['alpha']:g}")
    labels = []
    for point in points:
        label = names.pop(point, [])
        labels.append("α " + ", ".join(label) if label else "")
    low = min([y for _, y in points] + [0.9])
    y_min = max(0.0, int(low * 20) / 20 - 0.05)
    markers = [
        Marker(p["t3_call_share"], p["recall"], f"operating point α {p['alpha']:g}", "s1")
        for p in curve
        if p["alpha"] in alphas and p["recall"] is not None
    ]
    share = _fuzzy_t3_share(r)
    summary = r.statement.get("recall_summary")
    if share is not None and summary and summary["fuzzy"]["recall_caught"] is not None:
        recall = float(summary["fuzzy"]["recall_caught"])
        markers.append(Marker(share, max(recall, y_min), "this batch", "s2"))
    y_ticks = nice_ticks(y_min, 1.0)
    chart = line_chart(
        "Cost-recall: share of calls sent to T3 against recall, sweeping alpha",
        Axes((0.0, 1.0), (y_min, 1.0), (0, 0.25, 0.5, 0.75, 1.0), y_ticks,
             "share of calls with a turn sent to T3", "recall (caught)",
             percent, percent),
        [Series("calibration, out-of-family scores", points, "s1", labels)],
        markers,
    )  # fmt: skip
    keys = legend([("s1", "calibration (out-of-family scores), one point per alpha"),
                   ("ring1", "operating point"), ("ring", "this batch")])  # fmt: skip
    return (
        f"<figure>{keys}{chart}<figcaption>Each point is one alpha: the conformal clear threshold "
        "it gives, the share of calibration calls with any turn in the review band, and the "
        "share of calibration violations at or above the clear threshold. Scores come from "
        "models trained without the turn's family, so this is the cost of the guarantee on "
        "phrasing the model has not seen. The orange ring is this batch: calls with a T3 "
        "finding, and fuzzy recall if labelled.</figcaption></figure>"
    )


def _reliability_chart(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    assert cascade is not None
    bins = reliability(cascade, r.policy.fuzzy_rules)
    points = [(b["mean_score"], b["observed"]) for b in bins]
    labels = [f"n={b['turns']}" for b in bins]
    ticks = (0, 0.25, 0.5, 0.75, 1.0)
    chart = line_chart(
        "Reliability of T2 scores on out-of-family calibration turns",
        Axes((0.0, 1.0), (0.0, 1.0), ticks, ticks, "mean T2 score in bin",
             "share of turns that are violations", percent, percent),
        [Series("", [(0.0, 0.0), (1.0, 1.0)], "ref", line=True),
         Series("calibration turns (10 bins)", points, "s2", labels)],
    )  # fmt: skip
    keys = legend([("s2", "calibration turns, 10 score bins"), ("ref", "perfectly calibrated")])
    return (
        f"<figure>{keys}{chart}<figcaption>On the dashed line a score would be a probability. "
        "T2 is trained with balanced class weights, so its scores rank turns but are not "
        "probabilities; the conformal thresholds use the ranking only.</figcaption></figure>"
    )


def _curve_table(curve: list[dict[str, Any]], rules: tuple[FuzzyRule, ...]) -> str:
    rows = [
        [f"{p['alpha']:g}"]
        + [f"{p['clear_below'][rule.id]:.4f}" for rule in rules]
        + [_p(p["t3_call_share"]), _p(p["recall"])]
        for p in curve
    ]
    headers = ["alpha"] + [f"{escape(rule.id)} clear below" for rule in rules]
    headers += ["calls to T3", "recall"]
    planted = curve[0]["planted"] if curve else 0
    calls = curve[0]["calls"] if curve else 0
    return (
        f"<h3>Cost-recall points (calibration: {calls} calls, {planted} violating turns)</h3>"
        + _table(headers, rows, numeric=set(range(len(headers))))
    )


def _miss_table(r: ReportInputs) -> str:
    if r.metrics is None:
        return ""
    rows = [
        [
            escape(SPLIT_NAMES.get(row["split"], row["split"])),
            ", ".join(f"{a:g}" for a in row["alpha"]),
            f"{row['missed']}/{row['planted']}",
            f"{_p(row['miss_rate'])}{_ci(row['miss_rate_ci95'])}",
        ]
        for row in achieved_miss(r.metrics, r.policy.fuzzy_rules)
    ]
    return (
        "<h3>Target alpha against the miss rate this batch achieved (fuzzy rules)</h3>"
        + _table(["Split", "alpha", "Missed / planted", "Miss rate [95% CI]"], rows, {2, 3})
        + '<p class="muted">A miss is a planted violation with no finding at all (neither FAIL '
        "nor ESCALATE). Small n means a wide interval; the interval, not the point, is the "
        "claim.</p>"
    )


# --- assurance layer -----------------------------------------------------------------------


def _assurance(r: ReportInputs) -> str:
    s = r.statement
    return (
        '<h2 id="assurance">Assurance layer</h2>'
        + _health(r)
        + _canaries(r)
        + _unflagged(s)
        + _drift(r)
        + _records(s)
    )


def _health(r: ReportInputs) -> str:
    health = r.statement["health"]
    reasons = {
        "HEALTHY": "every deterministic-rule canary was caught and the run-time invariant "
        "checks found no breach.",
        "DEGRADED": "a deterministic-rule canary was missed or a run-time invariant check "
        "failed; `voxassure run --strict` exits 3 in this state.",
        "UNKNOWN": "no canaries were injected (--no-canaries), so nothing checked the auditor.",
    }
    breaches = r.statement["invariant_breaches"]
    listed = (
        "<ul>" + "".join(f"<li>{escape(b)}</li>" for b in breaches) + "</ul>"
        if breaches
        else '<p class="muted">Run-time invariant checks (I1 one verdict per call, I4 evidence '
        "points at real turns, I13 every verdict stamped with this pack and version): 0 "
        "breaches.</p>"
    )
    return (
        f'<p><span class="health {escape(health)}">AUDITOR {escape(health)}</span> '
        f"{escape(reasons.get(health, ''))}</p>{listed}"
    )


def _canaries(r: ReportInputs) -> str:
    canaries = r.canaries
    if canaries is None:
        return '<h3>Canaries</h3><p class="muted">Not injected in this run.</p>'
    fuzzy = {rule.id for rule in r.policy.fuzzy_rules}
    rows = [
        [
            f"<strong>{escape(row['rule'])}</strong>",
            "fuzzy" if row["rule"] in fuzzy else "exact",
            '<span class="ok">caught</span>'
            if row["caught"]
            else '<span class="miss">missed</span>',
            f'<span class="mono">{escape(row["id_hash"][:16])}</span>',
        ]
        for row in canaries["rows"]
    ]
    return (
        f"<h3>Canaries: {canaries['caught']}/{canaries['planted']} caught "
        f"(deterministic rules {canaries['deterministic_caught']}/"
        f"{canaries['deterministic_planted']})</h3>"
        '<p class="muted">Known-violating synthetic calls mixed blind into the batch at '
        "salted positions, audited like any call, then removed before anything was counted "
        "(I12). Only salted hashes of their ids are kept. A missed fuzzy canary is listed "
        "but does not decide health: fuzzy rules have a designed miss rate.</p>"
        + _table(["Rule", "Layer", "Result", "Canary (salted id hash)"], rows)
    )


def _unflagged(s: dict[str, Any]) -> str:
    unflagged = s["unflagged"]
    bound = unflagged.get("bound")
    if bound is None:
        text = (
            f"{unflagged['sampled']} PASS calls were drawn at random (seeded by the batch "
            "hash) into out/review_sample.jsonl. Reviewers mark each one; with k violations "
            f"found in n reviewed: {escape(unflagged['formula'])}."
        )
    else:
        text = (
            f"Of {bound['unflagged_sampled']} randomly sampled PASS calls, "
            f"{bound['violations_found']} had a real violation (labels play the reviewers), "
            f"so the true violation rate among unflagged calls is at most "
            f"{bound['upper_bound'] * 100:.1f}% (one-sided 95% Clopper–Pearson)."
        )
    return f"<h3>Unflagged calls</h3><p>{text}</p>"


def _drift(r: ReportInputs) -> str:
    drift = r.statement["drift"]
    alarms = drift["alarms"]
    if drift["baseline"] is None or not drift["checked"]:
        return '<h3>Drift</h3><p class="muted">One agent version in this batch: no drift check.</p>'
    rows = [
        [
            escape(alarm["version"]),
            f"<strong>{escape(alarm['rule'])}</strong>",
            f"{alarm['baseline_rate'] * 100:.1f}% (n={alarm['n_baseline']})",
            f"{alarm['rate'] * 100:.1f}% (n={alarm['n']})",
            f"{alarm['z']}",
            "not crossed"
            if alarm["detection"] is None
            else f"{alarm['detection']['calls']} calls"
            + (
                f" / {alarm['detection']['hours']} h"
                if alarm["detection"]["hours"] is not None
                else ""
            ),
        ]
        for alarm in alarms
    ]
    charts = "".join(_cusum_chart(r, alarm) for alarm in alarms[:MAX_DRIFT_CHARTS])
    table = (
        _table(
            [
                "Version",
                "Rule",
                f"Rate on {escape(drift['baseline'])}",
                "Rate",
                "z",
                "CUSUM crosses after",
            ],
            rows,
            {2, 3, 4},
        )
        if rows
        else f'<p class="ok">No alarm: no rule is worse on a newer version than on '
        f"{escape(drift['baseline'])} ({len(drift['checked'])} version-rule pairs checked).</p>"
    )
    return (
        f"<h3>Drift by agent version (baseline {escape(drift['baseline'])})</h3>"
        f'<p class="muted">{escape(drift["method"])}. Findings, not labels, so this works on '
        "unlabelled batches.</p>"
        + table
        + (f'<div class="charts">{charts}</div>' if charts else "")
    )


def _cusum_chart(r: ReportInputs, alarm: dict[str, Any]) -> str:
    path = cusum_path(r.verdicts, r.calls, alarm["rule"], alarm["version"], alarm["baseline_rate"])
    if not path:
        return ""
    top = max(max(path), CUSUM_THRESHOLD) * 1.1
    n = len(path)
    markers = []
    if alarm["detection"] is not None:
        at = alarm["detection"]["calls"]
        markers.append(Marker(at, path[at - 1], f"alarm at call {at}", "bad"))
    chart = line_chart(
        f"CUSUM for {alarm['rule']} on {alarm['version']}",
        Axes((1, n), (0, top), nice_ticks(1, n), nice_ticks(0, top),
             f"calls on {alarm['version']}, in time order", "CUSUM score"),
        [Series("", list(enumerate(path, start=1)), "s1", line=True, dots=False)],
        markers,
        [Guide(CUSUM_THRESHOLD, f"threshold {CUSUM_THRESHOLD}")],
    )  # fmt: skip
    return (
        f"<figure>{chart}<figcaption>{escape(alarm['rule'])} on {escape(alarm['version'])}: "
        f"{alarm['rate'] * 100:.1f}% of calls against {alarm['baseline_rate'] * 100:.1f}% on "
        "the baseline. The score rises on each violation and falls slowly on clean calls; "
        "crossing the line means a doubled rate is 100 times likelier than no change."
        "</figcaption></figure>"
    )


def _records(s: dict[str, Any]) -> str:
    degraded = s["degraded_rules"]
    log = s["audit_log"]
    ingest = s["ingest"]
    return (
        "<h3>Records</h3><ul>"
        f"<li>Degraded-mode rules (inputs missing, so fail-closed): "
        f"{escape(', '.join(degraded)) if degraded else 'none'}</li>"
        f"<li>Ingest: {ingest['errors']} malformed records skipped, "
        f"{ingest['duplicates_dropped']} duplicates dropped, {ingest['conflicts']} conflicts</li>"
        f"<li>Incidents: {s['incidents']} critical-violation records in out/incidents/</li>"
        f"<li>Audit log: {log['records']} hash-chained records, head "
        f'<span class="mono">{escape(log["head"])}</span>. Check with '
        "<code>voxassure verify-log --log out/audit_log.jsonl</code>.</li></ul>"
    )


# --- call explorer -------------------------------------------------------------------------


def _priority(verdict: Verdict, review_ids: frozenset[str]) -> int:
    if any(
        f.severity is Severity.CRITICAL and f.outcome is Outcome.VIOLATION for f in verdict.findings
    ):
        return 0
    if verdict.verdict is VerdictKind.FAIL:
        return 1
    if verdict.verdict is VerdictKind.ESCALATE:
        return 2
    return 3 if verdict.call_id in review_ids else 4


def _chosen(r: ReportInputs) -> list[Verdict]:
    """Every call if the batch is small enough; otherwise the most important first
    (critical, FAIL, ESCALATE, review sample), kept in batch order."""
    if len(r.verdicts) <= MAX_EXPLORER_CALLS:
        return r.verdicts
    ranked = sorted(
        range(len(r.verdicts)), key=lambda i: (_priority(r.verdicts[i], r.review_ids), i)
    )
    return [r.verdicts[i] for i in sorted(ranked[:MAX_EXPLORER_CALLS])]


def segments(text: str, spans: list[tuple[int, int, str]]) -> list[list[str]]:
    """The text cut at every span edge: [piece, "rules covering it" or ""]."""
    edges = {0, len(text)}
    for start, end, _ in spans:
        edges.update((max(0, min(start, len(text))), max(0, min(end, len(text)))))
    cuts = sorted(edges)
    pieces: list[list[str]] = []
    for start, end in itertools.pairwise(cuts):
        if start == end:
            continue
        rules = ",".join(sorted({rule for s, e, rule in spans if s <= start and end <= e}))
        if pieces and pieces[-1][1] == rules:
            pieces[-1][0] += text[start:end]
        else:
            pieces.append([text[start:end], rules])
    return pieces or [["", ""]]


def call_data(verdict: Verdict, call: Call) -> dict[str, Any]:
    spans: dict[int, list[tuple[int, int, str]]] = {}
    flagged: set[int] = set()
    for finding in verdict.findings:
        if finding.turn_idx is None:
            continue
        flagged.add(finding.turn_idx)
        if finding.span is not None:
            spans.setdefault(finding.turn_idx, []).append((*finding.span, finding.rule))
    turns = [
        {
            "i": turn.idx,
            "sp": "A" if turn.speaker is Speaker.AGENT else "C",
            "seg": segments(turn.text, spans.get(turn.idx, [])),
            "asr": turn.asr_conf,
            "flag": turn.idx in flagged,
        }
        for turn in sorted(call.turns, key=lambda t: (t.idx, t.speaker.value))
    ]
    events = [
        " ".join(
            part
            for part in (
                f"{event.t:.1f}s" if event.t is not None else "",
                event.type,
                event.name or "",
                event.result or "",
                f"by {event.by}" if event.by else "",
            )
            if part
        )
        for event in call.events or ()
    ]
    return {
        "id": verdict.call_id,
        "v": verdict.verdict.value,
        "p": call.purpose,
        "l": call.language or "",
        "av": call.agent_version,
        "t": call.started_at.isoformat() if call.started_at else "start time unknown",
        "dr": list(verdict.degraded_rules),
        "f": [
            {
                "r": f.rule,
                "s": f.severity.value,
                "o": f.outcome.value,
                "tier": f.tier.value,
                "i": f.turn_idx,
                "c": f.cite,
                "k": f.confidence,
                "m": f.message,
            }
            for f in verdict.findings
        ],
        "turns": turns,
        "ev": events,
    }


def _json_for_script(value: object) -> str:
    """JSON that cannot close or break out of the <script> element it sits in."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _explorer(r: ReportInputs) -> str:
    chosen = _chosen(r)
    data = {
        "asr_trust": r.policy.pack.defaults.asr_trust,
        "calls": [call_data(v, r.calls[v.call_id]) for v in chosen],
    }
    shown = (
        f"All {len(chosen)} calls of the batch."
        if len(chosen) == len(r.verdicts)
        else f"{len(chosen)} of {len(r.verdicts)} calls: critical violations, FAIL, ESCALATE "
        "and the review sample first; every verdict is in out/verdicts.jsonl."
    )
    return (
        '<h2 id="explorer">Call explorer</h2>'
        f'<p class="lead">{shown} Pick a call to replay it: highlighted text is the evidence a '
        "finding points at (hover for the rule); click a finding to jump to its turn. "
        "Transcripts are redacted.</p>"
        '<div class="filters"><select id="f-verdict"><option value="">all verdicts</option>'
        "<option>FAIL</option><option>ESCALATE</option><option>PASS</option></select>"
        '<select id="f-rule"><option value="">any rule</option></select>'
        '<select id="f-severity"><option value="">any severity</option>'
        "<option>critical</option><option>major</option><option>minor</option></select>"
        '<input id="f-search" type="search" placeholder="call id" aria-label="call id">'
        '<span id="call-count" class="muted"></span></div>'
        '<div class="explorer"><div id="call-list"></div><div id="call-detail">'
        '<p class="muted">Select a call.</p></div></div>'
        f'<script type="application/json" id="calls-data">{_json_for_script(data)}</script>'
    )


def _footer(r: ReportInputs) -> str:
    return (
        "</main><footer>Generated by VoxAssure "
        f"{escape(r.statement['auditor_version'])} from this run's outputs. Self-contained: "
        "no network access, no external assets.</footer>"
    )
