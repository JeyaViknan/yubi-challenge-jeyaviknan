"""The Integrity page: can these results be trusted, and did agent behaviour change?

Two tabs, kept apart on purpose. "Auditor self-checks" is about Argus (planted test calls,
run-time invariants, the sealed audit log, the passed-call sample, input quality).
"Agent behaviour" is about the audited agents (drift alarms by version). The same check
summaries feed the Overview's health panel, so the two pages cannot disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.assurance.drift import CUSUM_THRESHOLD, cusum_path
from voxassure.report.facts import LAYER_NAMES, audit_crumb, rule_info
from voxassure.report.svg import Axes, Guide, Marker, Series, line_chart, nice_ticks
from voxassure.report.ui import (
    about,
    chip,
    empty,
    kpi,
    kpis,
    num,
    page_head,
    panel,
    pct,
    route,
    table,
    tabs,
)

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

MAX_DRIFT_CHARTS = 4
INVARIANTS = (
    ("I1", "Every audited call got exactly one verdict."),
    ("I4", "Every piece of evidence points at a turn that exists in the call."),
    ("I13", "Every verdict is stamped with this policy pack and auditor version."),
)
STATUS = {"ok": "Passed", "warn": "Attention", "bad": "Failed", "neutral": "Not run"}
HEALTH = {
    "HEALTHY": (
        "ok",
        "Argus passed its self-checks on this audit",
        "Every planted test call on an exact rule was caught and no run-time check failed. "
        "The results can be relied on as far as these checks reach.",
    ),
    "DEGRADED": (
        "bad",
        "Argus failed a self-check: treat this audit as incomplete",
        "A planted test call on an exact rule was missed, or a run-time check failed. "
        "`voxassure run --strict` exits 3 in this state.",
    ),
    "UNKNOWN": (
        "neutral",
        "Argus did not test itself on this audit",
        "No test calls were planted (--no-canaries), so nothing confirmed that Argus was working.",
    ),
}


@dataclass(frozen=True)
class Check:
    key: str
    title: str
    kind: str  # ok | warn | bad | neutral
    result: str  # short, escaped
    guarantee: str  # what passing this check means, escaped
    detail: str = ""  # HTML shown when the row is opened


def status_banner(r: ReportInputs, compact: bool = False) -> str:
    """The health statement both the Overview and Integrity open with."""
    s = r.statement
    health = s["health"]
    kind, title, text = HEALTH.get(health, ("neutral", health, ""))
    if compact:
        facts = [c.title + ": " + c.result for c in checks(r)[:3]]
        text = " · ".join(facts)
    link = f'<a class="go" href="{route("integrity")}">Integrity</a>' if compact else ""
    return (
        f'<div class="banner {kind}" data-health="{escape(health)}">'
        f'<span class="banner-ico {kind}" aria-hidden="true"></span>'
        f'<div class="banner-text"><p class="banner-title">{escape(title)}</p>'
        f"<p>{escape(text)}</p></div>{link}</div>"
    )


def checks(r: ReportInputs) -> list[Check]:
    s = r.statement
    return [_canaries(r), _invariants(s), _audit_log(s), _sample(s), _inputs(s)]


def drift_check(r: ReportInputs) -> Check:
    drift = r.statement["drift"]
    if drift["baseline"] is None or not drift["checked"]:
        return Check("drift", "Agent behaviour", "neutral", "one version", "")
    n = sum(1 for a in drift["alarms"] if a["alarm"])
    if n:
        return Check("drift", "Agent behaviour", "warn", f"{n} drift alarm{'s' * (n > 1)}", "")
    return Check("drift", "Agent behaviour", "ok", "no drift alarms", "")


def integrity_page(r: ReportInputs) -> str:
    s = r.statement
    canaries = s["canaries"]
    unflagged = s["unflagged"].get("bound")
    ingest = s["ingest"]
    problems = ingest["errors"] + ingest["conflicts"] + len(s["degraded_rules"])
    drift = drift_check(r)
    figures = kpis(
        [
            kpi(
                "Planted test calls",
                f"{canaries['caught']}/{canaries['planted']}" if canaries else "–",
                "caught" if canaries else "not planted",
                tone="ok"
                if canaries and canaries["status"] == "HEALTHY"
                else ("bad" if canaries else "neutral"),
            ),
            kpi(
                "Invariant breaches",
                num(len(s["invariant_breaches"])),
                "checked on this run",
                tone="bad" if s["invariant_breaches"] else "ok",
            ),
            kpi("Audit log", num(s["audit_log"]["records"]), "records, hash-chained", tone="ok"),
            kpi(
                "Hidden in passed calls",
                f"≤ {pct(unflagged['upper_bound'])}" if unflagged else "–",
                "95% upper bound" if unflagged else "awaiting review",
                tone=("ok" if unflagged["upper_bound"] <= 0.05 else "warn")
                if unflagged
                else "neutral",
            ),
            kpi(
                "Input issues",
                num(problems),
                "malformed, conflicting or fail-closed",
                tone="warn" if problems else "ok",
            ),
            kpi(
                "Drift alarms",
                drift.result.split(" ")[0] if drift.kind == "warn" else "0",
                "between agent versions" if drift.kind != "neutral" else "one agent version",
                route("integrity", tab="agents"),
                drift.kind,
            ),
        ],
        "Integrity figures",
    )
    alarm_count = sum(1 for a in s["drift"]["alarms"] if a["alarm"])
    agents_label = "Agent behaviour" + (
        f' <span class="tab-n warn">{alarm_count}</span>' if alarm_count else ""
    )
    return (
        '<section class="page page-integrity" data-page="integrity" '
        'aria-labelledby="integrity-title">'
        + page_head(
            "integrity",
            "Integrity",
            "Whether Argus can be trusted on this audit, and whether the audited agents "
            "changed behaviour between versions.",
            f"Audit · {audit_crumb(r)}",
        )
        + ("" if r.statement["health"] == "HEALTHY" else status_banner(r))  # the tiles say it
        + figures
        + tabs(
            "integrity",
            [
                ("checks", "Auditor self-checks", _checks_panel(r)),
                ("agents", agents_label, _drift(r)),
            ],
        )
        + "</section>"
    )


def _checks_panel(r: ReportInputs) -> str:
    rows = []
    for check in checks(r):
        rows.append(
            f'<details class="check-row" id="check-{check.key}"><summary>'
            f'<span class="cr-status">{chip(check.kind, STATUS[check.kind])}</span>'
            f'<span class="cr-main"><span class="cr-title">{escape(check.title)}</span>'
            f'<span class="cr-what">{check.guarantee}</span></span>'
            f'<span class="cr-result">{check.result}</span>'
            '<span class="chev" aria-hidden="true"></span></summary>'
            f'<div class="cr-detail">{check.detail}</div></details>'
        )
    header = (
        '<div class="list-head checks-head" aria-hidden="true"><span>Status</span>'
        "<span>Check</span>"
        '<span class="num">Result</span><span></span></div>'
    )
    return panel(
        "Self-checks",
        header + "".join(rows),
        pid="checks-title",
        sub="Each check tests the auditor, not the agents. Open a row for the evidence.",
        flush=True,
    )


def _canaries(r: ReportInputs) -> Check:
    canaries = r.canaries
    title = "Planted test calls (canaries)"
    if canaries is None:
        return Check(
            "canaries",
            title,
            "neutral",
            "not planted",
            "This run had --no-canaries, so no known-violating calls were mixed in.",
        )
    kind = "ok" if canaries["status"] == "HEALTHY" else "bad"
    rows = []
    for row in canaries["rows"]:
        info = rule_info(r.policy, row["rule"])
        result = chip("ok", "caught") if row["caught"] else chip("bad", "missed")
        rows.append(
            [
                f'{escape(info.title)} <span class="mono muted">{escape(info.id)}</span>',
                escape(LAYER_NAMES[info.layer]),
                result,
                f'<span class="mono">{escape(row["id_hash"][:16])}</span>',
            ]
        )
    detail = (
        f"<p>Exact rules: {canaries['deterministic_caught']} of "
        f"{canaries['deterministic_planted']} caught; these decide health. A missed "
        "language-model canary is listed but does not, since those rules have a designed miss "
        "rate.</p>"
        + table(["Rule broken on purpose", "Detected by", "Result", "Salted id hash"], rows)
    )
    return Check(
        "canaries",
        title,
        kind,
        f"{canaries['caught']} of {canaries['planted']} caught",
        "Known-violating calls were mixed blind into the batch, audited like any other and "
        "removed before anything was counted.",
        detail,
    )


def _invariants(s: dict[str, Any]) -> Check:
    breaches = s["invariant_breaches"]
    items = "".join(f'<li><span class="mono">{k}</span> {escape(v)}</li>' for k, v in INVARIANTS)
    if breaches:
        items += "".join(f'<li class="bad-text">{escape(b)}</li>' for b in breaches)
    return Check(
        "invariants",
        "Run-time invariants",
        "bad" if breaches else "ok",
        f"{len(breaches)} {'breach' if len(breaches) == 1 else 'breaches'}",
        "Properties checked on this run's own outputs before they were written.",
        f'<ul class="plain">{items}</ul>',
    )


def _audit_log(s: dict[str, Any]) -> Check:
    log = s["audit_log"]
    return Check(
        "log",
        "Audit log",
        "ok",
        f"{num(log['records'])} records",
        "Every verdict is recorded by hash; each record seals the one before it.",
        "<p>A changed or removed record breaks the chain. This page cannot check the file "
        "itself; run the command below.</p>"
        f'<p class="hash"><span class="muted">Head</span> <code>{escape(log["head"])}</code></p>'
        "<p><code>voxassure verify-log --log out/audit_log.jsonl</code></p>",
    )


def _sample(s: dict[str, Any]) -> Check:
    unflagged = s["unflagged"]
    bound = unflagged.get("bound")
    formula = f'<p class="muted">{escape(unflagged["formula"])}</p>'
    if bound is None:
        return Check(
            "sample",
            "Passed-call sample",
            "neutral",
            f"{num(unflagged['sampled'])} awaiting review",
            "Randomly chosen passed calls, to bound violations hidden among them.",
            f"<p>{num(unflagged['sampled'])} randomly chosen passed calls are in "
            "out/review_sample.jsonl. Once reviewers mark them, they give an upper bound on "
            f"violations hidden among passed calls.</p>{formula}",
        )
    return Check(
        "sample",
        "Passed-call sample",
        "ok" if bound["upper_bound"] <= 0.05 else "warn",
        f"≤ {pct(bound['upper_bound'])} hidden",
        "Randomly chosen passed calls, checked against labels, bound what passed calls hide.",
        f"<p>Of {num(bound['unflagged_sampled'])} randomly sampled passed calls, "
        f"{bound['violations_found']} had a real violation (the labels play the reviewers). "
        f"So at most {pct(bound['upper_bound'])} of passed calls break a rule, with 95% "
        f"confidence (one-sided Clopper-Pearson).</p>{formula}",
    )


def _inputs(s: dict[str, Any]) -> Check:
    ingest = s["ingest"]
    degraded = s["degraded_rules"]
    problems = ingest["errors"] + ingest["conflicts"] + len(degraded)
    rows = [
        ["Malformed records skipped", num(ingest["errors"])],
        ["Duplicates dropped", num(ingest["duplicates_dropped"])],
        ["Conflicting records", num(ingest["conflicts"])],
        ["Rules in fail-closed mode", escape(", ".join(degraded)) if degraded else "none"],
        ["Incident records written to out/incidents/", num(s["incidents"])],
    ]
    return Check(
        "inputs",
        "Input quality",
        "warn" if problems else "ok",
        f"{num(problems)} issue{'s' * (problems != 1)}" if problems else "clean",
        "Bad or missing inputs are counted and their rules fail closed, never passed.",
        table(["Input", "Count"], rows, numeric={1}),
    )


def _drift(r: ReportInputs) -> str:
    drift = r.statement["drift"]
    method = about(
        "How drift is detected",
        f"<p>Each newer agent version is compared rule by rule with the baseline "
        f"{escape(str(drift['baseline']))}. An alarm needs a significant rise (one-sided z ≥ 3) "
        "and at least 5 violations. A CUSUM on each alarmed pair shows how many calls it took "
        "to notice. Uses findings, not labels, so it works on any batch.</p>",
    )
    if drift["baseline"] is None or not drift["checked"]:
        return panel(
            "Drift alarms",
            empty(
                "Only one agent version",
                "Drift is measured by comparing agent versions; this batch has one.",
            ),
            pid="drift-title",
        )
    alarms = [a for a in drift["alarms"] if a["alarm"]]
    charts = "".join(_cusum_chart(r, alarm) for alarm in alarms[:MAX_DRIFT_CHARTS])
    baseline = escape(str(drift["baseline"]))
    sub = (
        f"Each rule's violation rate on {baseline} (hollow) and on the newer version (solid). "
        "Alarms first; a long line to the right is a rule that got worse."
        if alarms
        else f"No alarms across {len(drift['checked'])} version-rule pairs: each rule's rate on "
        f"the newer version (solid) is in line with {baseline} (hollow)."
    )
    return panel(
        "Drift alarms" if alarms else "No drift",
        _drift_rows(r, drift),
        pid="drift-title",
        sub=sub,
        flush=True,
        foot=method,
    ) + (f'<div class="charts">{charts}</div>' if charts else "")


def _drift_rows(r: ReportInputs, drift: dict[str, Any]) -> str:
    """Every checked (rule, version) pair as a dumbbell from the baseline rate to the newer
    version's rate, on one shared scale, so the alarm reads against the rules that held."""
    pairs = sorted(drift["checked"], key=lambda a: (not a["alarm"], -a["z"], a["rule"]))
    top = max([max(a["rate"], a["baseline_rate"]) for a in pairs] + [0.01])
    scale = next((x for x in (0.05, 0.1, 0.2, 0.25, 0.4, 0.5, 0.75, 1.0) if x >= top), 1.0)
    rows = []
    for alarm in pairs:
        info = rule_info(r.policy, alarm["rule"])
        low, high = sorted((alarm["baseline_rate"], alarm["rate"]))
        kind = "bad" if alarm["alarm"] else "up" if alarm["rate"] > alarm["baseline_rate"] else ""
        after = "–"
        if alarm["detection"] is not None:
            after = f"{alarm['detection']['calls']} calls"
            if alarm["detection"]["hours"] is not None:
                after += f" · {alarm['detection']['hours']} h"
        rule = (
            f'<a href="{route("calls", rule=alarm["rule"], version=alarm["version"])}">'
            f"{escape(info.title)}</a>"
            if alarm["alarm"]
            else escape(info.title)
        )
        rows.append(
            f'<li class="db-row {kind}"><span class="db-rule"><span class="db-title">{rule}</span>'
            f'<span class="t-sub"><span class="mono">{escape(info.id)}</span> · agent '
            f'<span class="mono">{escape(alarm["version"])}</span></span></span>'
            f'<span class="db-track" role="img" aria-label="{escape(info.id)}: '
            f'{pct(alarm["baseline_rate"])} on the baseline, {pct(alarm["rate"])} now">'
            f'<i class="db-line" style="left:{low / scale * 100:.1f}%;'
            f'width:{(high - low) / scale * 100:.1f}%"></i>'
            f'<i class="db-dot base" style="left:{alarm["baseline_rate"] / scale * 100:.1f}%"></i>'
            f'<i class="db-dot now" style="left:{alarm["rate"] / scale * 100:.1f}%"></i></span>'
            f'<span class="num db-rates">{pct(alarm["baseline_rate"])} → '
            f"<strong>{pct(alarm['rate'])}</strong></span>"
            f'<span class="num db-z">{_signed(alarm["z"])}</span>'
            f'<span class="num db-after{"" if alarm["detection"] else " muted"}">{after}</span>'
            "</li>"
        )
    ticks = "".join(
        f'<span style="left:{x / scale * 100:.1f}%">{pct(x, 0)}</span>'
        for x in (0, scale / 2, scale)
    )
    return (
        '<div class="list-head db-head" aria-hidden="true"><span>Rule</span>'
        f'<span class="db-scale">{ticks}</span><span class="num">Baseline → now</span>'
        '<span class="num">z</span><span class="num">Flagged after</span></div>'
        f'<ul class="db-list">{"".join(rows)}</ul>'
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
    return panel(
        f"How fast the rise was noticed: {info.id}",
        f'{chart}<p class="caption">The score climbs on every call that breaks '
        f"{escape(info.title.lower())} and drifts down on clean ones. Crossing the line means "
        "a doubled rate is 100 times likelier than no change: here after "
        f"{noticed} calls on {escape(alarm['version'])}.</p>",
        cls="chart-panel",
    )


def _signed(z: float) -> str:
    """z to one decimal, without a minus sign on values that round to zero ("-0.0")."""
    text = f"{z:.1f}"
    return "0.0" if text == "-0.0" else text
