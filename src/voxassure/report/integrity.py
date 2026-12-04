"""The Integrity page: can these results be trusted, and did agent behaviour change?

Two groups, kept apart on purpose. "Argus self-checks" is about the auditor (planted
test calls, run-time invariants, the sealed audit log, the passed-call sample, input
quality). "Agent behaviour by version" is about the audited agents (drift alarms).
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.assurance.drift import CUSUM_THRESHOLD, cusum_path
from voxassure.report.facts import LAYER_NAMES, rule_info
from voxassure.report.svg import Axes, Guide, Marker, Series, line_chart, nice_ticks
from voxassure.report.ui import dot, empty, head, more, num, pct, route, table

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

MAX_DRIFT_CHARTS = 4
INVARIANTS = (
    ("I1", "Every audited call got exactly one verdict."),
    ("I4", "Every piece of evidence points at a turn that exists in the call."),
    ("I13", "Every verdict is stamped with this policy pack and auditor version."),
)
HEALTH_TEXT = {
    "HEALTHY": "Every planted test call on an exact rule was caught and no run-time check "
    "failed. The results below can be relied on as far as these checks reach.",
    "DEGRADED": "A planted test call on an exact rule was missed, or a run-time check failed. "
    "Treat this audit as incomplete; `voxassure run --strict` exits 3 in this state.",
    "UNKNOWN": "No test calls were planted in this run (--no-canaries), so nothing confirmed "
    "that Argus was working.",
}


def integrity_page(r: ReportInputs) -> str:
    s = r.statement
    health = s["health"]
    kind = {"HEALTHY": "ok", "DEGRADED": "bad"}.get(health, "neutral")
    label = {"HEALTHY": "Working as designed", "DEGRADED": "Degraded", "UNKNOWN": "Not checked"}
    return (
        '<section class="page page-integrity" data-page="integrity" '
        'aria-labelledby="integrity-title">'
        '<div class="page-head"><h1 id="integrity-title">Integrity</h1>'
        '<p class="lede">Whether Argus itself can be trusted on this audit, and whether the '
        "audited agents changed behaviour between versions.</p></div>"
        f'<div class="status-block {kind}">{dot(kind)}<div><p class="status-title">'
        f"Argus: {escape(label.get(health, health))}</p>"
        f"<p>{escape(HEALTH_TEXT.get(health, ''))}</p></div></div>"
        + head("Argus self-checks", "Each check tests the auditor, not the agents.")
        + '<ul class="checks">'
        + _canaries(r)
        + _invariants(s)
        + _audit_log(s)
        + _sample(s)
        + _inputs(s)
        + "</ul>"
        + _drift(r)
        + "</section>"
    )


def _check(kind: str, title: str, result: str, body: str, detail: str = "") -> str:
    return (
        f'<li class="check">{dot(kind)}<div class="check-main"><p class="check-title">'
        f'{escape(title)}<span class="check-result">{result}</span></p>'
        f'<p class="check-body">{body}</p>{detail}</div></li>'
    )


def _canaries(r: ReportInputs) -> str:
    canaries = r.canaries
    if canaries is None:
        return _check(
            "neutral",
            "Planted test calls (canaries)",
            "not planted",
            "This run had --no-canaries, so no known-violating calls were mixed in.",
        )
    kind = "ok" if canaries["status"] == "HEALTHY" else "bad"
    rows = []
    for row in canaries["rows"]:
        info = rule_info(r.policy, row["rule"])
        result = (
            '<span class="ok-text">caught</span>'
            if row["caught"]
            else '<span class="bad-text">missed</span>'
        )
        rows.append(
            [
                f'{escape(info.title)} <span class="mono muted">{escape(info.id)}</span>',
                escape(LAYER_NAMES[info.layer]),
                result,
                f'<span class="mono">{escape(row["id_hash"][:16])}</span>',
            ]
        )
    detail = more(
        "Show each planted call",
        table(["Rule broken on purpose", "Detected by", "Result", "Salted id hash"], rows),
    )
    return _check(
        kind,
        "Planted test calls (canaries)",
        f"{canaries['caught']} of {canaries['planted']} caught",
        f"Known-violating calls were mixed blind into the batch, audited like any other and "
        f"removed before anything was counted. Exact rules: {canaries['deterministic_caught']} "
        f"of {canaries['deterministic_planted']}; these decide health. A missed "
        "language-model canary is listed but does not, since those rules have a designed "
        "miss rate.",
        detail,
    )


def _invariants(s: dict[str, Any]) -> str:
    breaches = s["invariant_breaches"]
    items = "".join(f'<li><span class="mono">{k}</span> {escape(v)}</li>' for k, v in INVARIANTS)
    if breaches:
        items += "".join(f'<li class="bad-text">{escape(b)}</li>' for b in breaches)
    return _check(
        "bad" if breaches else "ok",
        "Run-time invariants",
        f"{len(breaches)} {'breach' if len(breaches) == 1 else 'breaches'}",
        "Properties checked on this run's own outputs before they were written.",
        f'<ul class="plain">{items}</ul>',
    )


def _audit_log(s: dict[str, Any]) -> str:
    log = s["audit_log"]
    return _check(
        "ok",
        "Audit log",
        f"{num(log['records'])} records",
        "Every verdict is recorded by hash in an append-only log where each record seals the "
        "one before it, so a changed or removed record breaks the chain. This page cannot "
        "check the file itself; run the command below.",
        f'<p class="hash"><span class="muted">Head</span> <code>{escape(log["head"])}</code></p>'
        "<p><code>voxassure verify-log --log out/audit_log.jsonl</code></p>",
    )


def _sample(s: dict[str, Any]) -> str:
    unflagged = s["unflagged"]
    bound = unflagged.get("bound")
    if bound is None:
        return _check(
            "neutral",
            "Passed-call sample",
            f"{num(unflagged['sampled'])} awaiting review",
            f"{num(unflagged['sampled'])} randomly chosen passed calls are in "
            "out/review_sample.jsonl. Once reviewers mark them, they give an upper bound on "
            "violations hidden among passed calls.",
            f'<p class="note muted">{escape(unflagged["formula"])}</p>',
        )
    return _check(
        "ok" if bound["upper_bound"] <= 0.05 else "warn",
        "Passed-call sample",
        f"≤ {pct(bound['upper_bound'])} hidden",
        f"Of {num(bound['unflagged_sampled'])} randomly sampled passed calls, "
        f"{bound['violations_found']} had a real violation (the labels play the reviewers). "
        f"So at most {pct(bound['upper_bound'])} of passed calls break a rule, with 95% "
        "confidence (one-sided Clopper-Pearson).",
        f'<p class="note muted">{escape(unflagged["formula"])}</p>',
    )


def _inputs(s: dict[str, Any]) -> str:
    ingest = s["ingest"]
    degraded = s["degraded_rules"]
    problems = ingest["errors"] + ingest["conflicts"] + len(degraded)
    body = (
        f"{num(ingest['errors'])} malformed records skipped · "
        f"{num(ingest['duplicates_dropped'])} duplicates dropped · "
        f"{num(ingest['conflicts'])} conflicting records · fail-closed rules: "
        f"{escape(', '.join(degraded)) if degraded else 'none'} · "
        f"{num(s['incidents'])} incident records written to out/incidents/"
    )
    return _check(
        "warn" if problems else "ok",
        "Input quality",
        "issues found" if problems else "clean",
        body,
    )


def _drift(r: ReportInputs) -> str:
    drift = r.statement["drift"]
    title = "Agent behaviour by version"
    if drift["baseline"] is None or not drift["checked"]:
        return head(title) + empty(
            "Only one agent version",
            "Drift is measured by comparing agent versions; this batch has one.",
        )
    alarms = [a for a in drift["alarms"] if a["alarm"]]
    lede = (
        f"Each newer version is compared rule by rule with {escape(drift['baseline'])}. An "
        "alarm needs a significant rise (one-sided z ≥ 3) and at least 5 violations. Uses "
        "findings, not labels, so it works on any batch."
    )
    if not alarms:
        return head(title, lede) + (
            f'<p class="ok-text">No alarms across {len(drift["checked"])} version-rule pairs.</p>'
        )
    rows = []
    for alarm in alarms:
        info = rule_info(r.policy, alarm["rule"])
        detection = alarm["detection"]
        after = "–"
        if detection is not None:
            after = f"{detection['calls']} calls"
            if detection["hours"] is not None:
                after += f" · {detection['hours']} h"
        rows.append(
            [
                f'<a href="{route("calls", rule=alarm["rule"], version=alarm["version"])}">'
                f'{escape(info.title)}</a> <span class="mono muted">{escape(info.id)}</span>',
                f'<span class="mono">{escape(alarm["version"])}</span>',
                f"{pct(alarm['baseline_rate'])} "
                f'<span class="muted">n={num(alarm["n_baseline"])}</span>',
                f'{pct(alarm["rate"])} <span class="muted">n={num(alarm["n"])}</span>',
                f"{alarm['z']:.1f}",
                after,
            ]
        )
    charts = "".join(_cusum_chart(r, alarm) for alarm in alarms[:MAX_DRIFT_CHARTS])
    return (
        head(title, lede)
        + table(
            [
                "Rule",
                "Version",
                f"Rate on {escape(drift['baseline'])}",
                "Rate",
                "z",
                "Flagged after",
            ],
            rows,
            numeric={2, 3, 4},
        )
        + (f'<div class="charts">{charts}</div>' if charts else "")
    )


def _cusum_chart(r: ReportInputs, alarm: dict[str, Any]) -> str:
    path = cusum_path(r.verdicts, r.calls, alarm["rule"], alarm["version"], alarm["baseline_rate"])
    if not path:
        return ""
    info = rule_info(r.policy, alarm["rule"])
    top = max(max(path), CUSUM_THRESHOLD) * 1.1
    n = len(path)
    markers = []
    if alarm["detection"] is not None:
        at = alarm["detection"]["calls"]
        markers.append(Marker(at, path[at - 1], f"alarm at call {at}", "bad"))
    chart = line_chart(
        f"Evidence of a rise in {alarm['rule']} on {alarm['version']}",
        Axes((1, n), (0, top), nice_ticks(1, n), nice_ticks(0, top),
             f"calls on {alarm['version']}, in time order", "cumulative evidence (CUSUM)"),
        [Series("", list(enumerate(path, start=1)), "s1", line=True, dots=False)],
        markers,
        [Guide(CUSUM_THRESHOLD, f"alarm line {CUSUM_THRESHOLD}")],
    )  # fmt: skip
    noticed = f"{alarm['detection']['calls']}" if alarm["detection"] else "–"
    return (
        f'<figure class="chart-card"><p class="fig-title">How fast the rise was noticed: '
        f"{escape(info.title)}</p>{chart}<figcaption>The score climbs on every call that breaks "
        "the rule and drifts down on clean ones. Crossing the line means a doubled rate is 100 "
        f"times likelier than no change: here after {noticed} calls on "
        f"{escape(alarm['version'])}.</figcaption></figure>"
    )
