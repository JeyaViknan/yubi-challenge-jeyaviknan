"""The Overview page: can Argus be trusted, how bad is it, and where to look first.

Order is deliberate: the self-check line comes first because every number under it
depends on Argus working; then one headline sentence and the verdict split; then a
ranked list of what needs attention, each row linking to the evidence.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.report.facts import (
    LAYER_NAMES,
    SEVERITY_RANK,
    SPLIT_LABELS,
    Bucket,
    RuleActivity,
    by_day,
    by_version,
    calls_with_critical,
    review_reasons,
    rule_activity,
    rule_info,
    split_catch,
)
from voxassure.report.ui import day_label, dot, num, pct, period, route, share

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

TOP_RULES = 5
TOP_REASONS = 3


def overview_page(r: ReportInputs) -> str:
    return (
        '<section class="page page-overview" data-page="overview" aria-label="Overview">'
        + integrity_line(r)
        + _headline(r)
        + _figures(r)
        + '<div class="columns"><section class="attention" aria-labelledby="attention-title">'
        + _attention(r)
        + '</section><aside class="period" aria-labelledby="period-title">'
        + _period(r)
        + "</aside></div>"
        + _detection(r)
        + "</section>"
    )


# --- 1. can Argus be trusted? ------------------------------------------------------------


def integrity_line(r: ReportInputs) -> str:
    s = r.statement
    health = s["health"]
    canaries = s["canaries"]
    breaches = s["invariant_breaches"]
    log = s["audit_log"]
    facts = []
    if canaries is not None:
        facts.append(f"{canaries['caught']} of {canaries['planted']} planted test calls caught")
    facts.append(f"{len(breaches)} invariant {'breach' if len(breaches) == 1 else 'breaches'}")
    facts.append(f"audit log of {num(log['records'])} records sealed with a hash chain")
    detail = " · ".join(facts)
    if health == "HEALTHY":
        kind, text = "ok", "Argus checked itself and found nothing wrong."
    elif health == "DEGRADED":
        missed = ", ".join(canaries["missed_rules"]) if canaries else ""
        reasons = []
        if missed:
            reasons.append(f"planted violations of {missed} were not caught")
        reasons += breaches
        kind = "bad"
        text = (
            "Argus failed a self-check, so these results may be incomplete: "
            + "; ".join(reasons)
            + "."
        )
    else:
        kind = "neutral"
        text = "Argus did not test itself in this run (no test calls were planted)."
    return (
        f'<div class="selfcheck {kind}" data-health="{escape(health)}">'
        f"{dot(kind)}<p><strong>{escape(text)}</strong> "
        f'<span class="muted">{escape(detail)}</span></p>'
        f'<a class="go" href="{route("integrity")}">Integrity</a></div>'
    )


# --- 2. how bad is it? -------------------------------------------------------------------


def _headline(r: ReportInputs) -> str:
    s = r.statement
    total = s["calls_audited"]
    verdicts = s["verdicts"]
    failed, review, passed = verdicts["FAIL"], verdicts["ESCALATE"], verdicts["PASS"]
    need = failed + review
    critical_calls = calls_with_critical(r.verdicts)
    if total == 0:
        title, sub = "No calls were audited", "The input had no readable calls."
    elif need == 0:
        title = f"All {num(total)} calls passed every rule"
        sub = "Nothing needs action in this audit."
    else:
        title = f"{num(need)} of {num(total)} calls need action"
        sub = (
            f"{num(failed)} broke a rule · {num(review)} are waiting for a person to decide · "
            f"{num(critical_calls)} have a critical violation"
        )
    bar = ""
    if total:
        parts = [
            ("FAIL", "fail", "Failed", failed),
            ("ESCALATE", "review", "Needs review", review),
            ("PASS", "pass", "Passed", passed),
        ]
        segs = "".join(
            f'<span class="seg-{cls}" style="flex-grow:{n}" title="{label}: {num(n)}"></span>'
            for _, cls, label, n in parts
            if n
        )
        keys = "".join(
            f'<a class="key" href="{route("calls", verdict=v)}">{dot(cls)}{label} '
            f'<span class="key-n">{num(n)}</span> <span class="muted">{share(n, total)}</span></a>'
            for v, cls, label, n in parts
        )
        bar = (
            f'<div class="verdict-bar" role="img" aria-label="{num(failed)} failed, '
            f'{num(review)} need review, {num(passed)} passed">{segs}</div>'
            f'<div class="keys">{keys}</div>'
        )
    return (
        '<div class="hero">'
        f'<h1 class="headline">{escape(title)}</h1><p class="subhead">{escape(sub)}</p>'
        f"{bar}</div>"
    )


def _figures(r: ReportInputs) -> str:
    s = r.statement
    total = s["calls_audited"]
    verdicts = s["verdicts"]
    need = verdicts["FAIL"] + verdicts["ESCALATE"]
    versions = by_version(r)
    batch = s["batch"]
    critical_calls = calls_with_critical(r.verdicts)
    critical_findings = s["violations_by_severity"]["critical"]
    unseen = next((c for c in split_catch(s) if c.split == "heldout"), None)
    familiar = next((c for c in split_catch(s) if c.split == "dev"), None)
    if unseen is not None:
        catch_value = pct(unseen.rate)
        catch_note = "of planted violations in phrasing Argus never trained on"
        if familiar is not None:
            catch_note += f" ({pct(familiar.rate)} on familiar phrasing)"
    else:
        catch_value = "Not measured"
        catch_note = "this batch has no labels to measure against"
    figures = [
        ("Calls audited", num(total),
         f"{period(batch['first_day'], batch['last_day'])} · {len(versions)} agent "
         f"version{'s' if len(versions) != 1 else ''}"),
        ("Need action", num(need), f"{share(need, total)} of calls failed or need review"),
        ("Critical", num(critical_calls),
         f"calls with a critical violation ({num(critical_findings)} violations in all)"),
        ("Caught on unseen phrasing", catch_value, catch_note),
    ]  # fmt: skip
    items = "".join(
        f'<div class="figure"><dt>{escape(label)}</dt><dd class="figure-value">{escape(value)}</dd>'
        f'<dd class="figure-note">{escape(note)}</dd></div>'
        for label, value, note in figures
    )
    return f'<dl class="figures">{items}</dl>'


# --- 3. what needs attention -------------------------------------------------------------


def _spark(values: tuple[int, ...]) -> str:
    if len(values) < 2 or not any(values):
        return '<span class="spark"></span>'
    top = max(values)
    bars = "".join(
        f'<i style="height:{max(8, round(v / top * 100))}%"></i>' if v else '<i class="zero"></i>'
        for v in values
    )
    return f'<span class="spark" aria-hidden="true">{bars}</span>'


def _row(href: str, marker: str, title: str, sub: str, figure: str, extra: str = "") -> str:
    return (
        f'<li><a class="att-row" href="{href}">{marker}'
        f'<span class="att-main"><span class="att-title">{title}</span>'
        f'<span class="att-sub">{sub}</span></span>{extra}'
        f'<span class="att-figure">{figure}</span><span class="arrow" aria-hidden="true">'
        "</span></a></li>"
    )


def _drift_rows(r: ReportInputs) -> list[str]:
    drift = r.statement["drift"]
    rows = []
    for alarm in drift["alarms"]:
        if not alarm["alarm"]:
            continue
        info = rule_info(r.policy, alarm["rule"])
        ratio = alarm["rate"] / alarm["baseline_rate"] if alarm["baseline_rate"] else None
        when = ""
        if alarm["detection"]:
            when = f" · flagged after {alarm['detection']['calls']} calls"
            if alarm["detection"]["hours"] is not None:
                when += f" ({alarm['detection']['hours']} h)"
        sub = (
            f"Agent {escape(alarm['version'])} breaks it on {pct(alarm['rate'])} of calls, "
            f"{pct(alarm['baseline_rate'])} on {escape(drift['baseline'])}{escape(when)}"
        )
        figure = f"{ratio:.1f}×" if ratio else "new"
        rows.append(
            _row(
                route("calls", rule=alarm["rule"], version=alarm["version"]),
                dot("warn", "changed"),
                f'<span class="tag changed">Changed</span> {escape(info.title)}',
                sub,
                f'<span class="fig-n">{figure}</span><span class="fig-l">the old rate</span>',
            )
        )
    return rows


def _rule_rows(activity: dict[str, RuleActivity], total: int) -> tuple[list[str], int]:
    broken = [a for a in activity.values() if a.violating]
    broken.sort(key=lambda a: (SEVERITY_RANK.get(a.info.severity, 3), -a.violating, a.info.id))
    rows = []
    for item in broken[:TOP_RULES]:
        info = item.info
        sub = (
            f'<span class="sev">{escape(info.severity)}</span> · '
            f'{escape(LAYER_NAMES[info.layer])} · <span class="mono">{escape(info.id)}</span>'
        )
        rows.append(
            _row(
                route("calls", rule=info.id),
                dot(info.severity, info.severity),
                escape(info.title),
                sub,
                f'<span class="fig-n">{num(item.violating)}</span>'
                f'<span class="fig-l">calls · {share(item.violating, total)}</span>',
                _spark(item.by_day),
            )
        )
    return rows, len(broken)


def _review_row(r: ReportInputs) -> str:
    review = r.statement["verdicts"]["ESCALATE"]
    if not review:
        return ""
    reasons = review_reasons(r)[:TOP_REASONS]
    sub = " · ".join(f"{escape(info.title)} ({num(n)})" for info, n in reasons)
    return _row(
        route("calls", verdict="ESCALATE"),
        dot("warn"),
        f"{num(review)} calls are waiting for a person to decide",
        f"Most common reasons: {sub}" if sub else "",
        f'<span class="fig-n">{num(review)}</span><span class="fig-l">to review</span>',
    )


def _attention(r: ReportInputs) -> str:
    s = r.statement
    activity = rule_activity(r)
    rule_rows, broken = _rule_rows(activity, s["calls_audited"])
    rows = _drift_rows(r)
    if s["degraded_rules"]:
        rows.append(
            _row(
                route("integrity"),
                dot("warn"),
                "Some rules ran in fail-closed mode",
                "Inputs they need were missing, so their calls were escalated: "
                + escape(", ".join(s["degraded_rules"])),
                "",
            )
        )
    rows += rule_rows
    review = _review_row(r)
    if review:
        rows.append(review)
    head = (
        '<div class="sec-head"><h2 id="attention-title">What needs attention</h2>'
        '<p class="lede">Ranked: what changed first, then the most serious rules by the number '
        "of calls they affect, then the review queue. Each row opens the matching calls.</p></div>"
    )
    if not rows:
        return head + (
            '<div class="empty"><p class="empty-title">Nothing needs attention</p>'
            "<p>No rule was broken and no call is waiting for review.</p></div>"
        )
    more = (
        f'<a class="go" href="{route("rules")}">All {broken} rules with violations</a>'
        if broken > TOP_RULES
        else f'<a class="go" href="{route("rules")}">All rules</a>'
    )
    return head + f'<ul class="att-list">{"".join(rows)}</ul><p class="sec-foot">{more}</p>'


# --- 4. better or worse, within this audit ------------------------------------------------


def _bar(bucket: Bucket) -> str:
    return (
        '<span class="mini-bar" aria-hidden="true">'
        f'<i class="seg-fail" style="width:{bucket.fail_share * 100:.1f}%"></i>'
        f'<i class="seg-review" style="width:{bucket.review_share * 100:.1f}%"></i></span>'
    )


def _period(r: ReportInputs) -> str:
    days = by_day(r)
    versions = by_version(r)
    drift = r.statement["drift"]
    alarms: dict[str, int] = {}
    for alarm in drift["alarms"]:
        if alarm["alarm"]:
            alarms[alarm["version"]] = alarms.get(alarm["version"], 0) + 1
    out = [
        '<div class="sec-head"><h2 id="period-title">This audit period</h2>'
        '<p class="lede">Share of each day\'s calls: '
        f'<span class="key">{dot("fail")}failed</span> '
        f'<span class="key">{dot("review")}need review</span></p></div>'
    ]
    if days:
        rows = "".join(
            f'<li><span class="p-label">{escape(day_label(b.label))}</span>{_bar(b)}'
            f'<span class="p-n">{pct(b.fail_share, 0)}</span></li>'
            for b in days
        )
        out.append(f'<ul class="p-list">{rows}</ul>')
        if len(days) > 1:
            low = min(days, key=lambda b: b.fail_share)
            high = max(days, key=lambda b: b.fail_share)
            out.append(
                f'<p class="note">Failed share ranged from {pct(low.fail_share)} '
                f"({escape(day_label(low.label))}) to {pct(high.fail_share)} "
                f"({escape(day_label(high.label))}).</p>"
            )
    else:
        out.append('<p class="note">Calls carry no start times, so there is no daily view.</p>')
    if versions:
        version_rows = []
        for index, bucket in enumerate(versions):
            tags = []
            if index == 0 and len(versions) > 1:
                tags.append('<span class="tag">baseline</span>')
            if alarms.get(bucket.label):
                n = alarms[bucket.label]
                tags.append(
                    f'<span class="tag changed">{n} rule{"s" if n > 1 else ""} worse</span>'
                )
            version_rows.append(
                f'<li><a href="{route("calls", version=bucket.label)}">'
                f'<span class="p-label mono">{escape(bucket.label)}</span>{"".join(tags)}'
                f'<span class="p-sub">{num(bucket.calls)} calls</span>'
                f'<span class="p-n">{pct(bucket.fail_share)} failed</span></a></li>'
            )
        out.append(
            '<h3 class="minor-head">By agent version</h3>'
            f'<ul class="p-list versions">{"".join(version_rows)}</ul>'
        )
    out.append(
        '<p class="note muted">Covers this audit only. Earlier audits are not stored in this '
        "report, so there is no earlier history to compare against.</p>"
    )
    return "".join(out)


# --- 5. how much does Argus catch? -----------------------------------------------------------


def _detection(r: ReportInputs) -> str:
    s = r.statement
    head = (
        '<section class="catch" aria-labelledby="catch-title"><div class="sec-head">'
        '<h2 id="catch-title">How much Argus catches</h2>'
    )
    unflagged = s["unflagged"]
    bound: dict[str, Any] | None = unflagged.get("bound")
    catches = split_catch(s)
    if not catches:
        sample = (
            f"{num(unflagged['sampled'])} randomly chosen passed calls are listed in "
            "out/review_sample.jsonl. Once reviewers mark them, they bound how many violations "
            "the passed calls hide."
        )
        return head + (
            '<p class="lede">This batch has no labels, so the catch rate cannot be measured '
            f"on it.</p></div><p>{escape(sample)}</p>"
            f'<p class="sec-foot"><a class="go" href="{route("detection")}">Detection</a></p>'
            "</section>"
        )
    cells = []
    for c in catches:
        label, description = SPLIT_LABELS[c.split]
        cells.append(
            f'<div class="catch-cell"><p class="catch-label">{escape(label)}</p>'
            f'<p class="catch-value">{pct(c.rate)}</p>'
            f'<p class="catch-note">{num(c.caught)} of {num(c.planted)} planted violations · '
            f"at least {pct(c.low)} (95%)</p>"
            f'<p class="catch-desc">{escape(description)}</p></div>'
        )
    if bound is not None:
        cells.append(
            '<div class="catch-cell"><p class="catch-label">Hidden among passed calls</p>'
            f'<p class="catch-value">≤ {pct(bound["upper_bound"])}</p>'
            f'<p class="catch-note">{bound["violations_found"]} violations in '
            f"{num(bound['unflagged_sampled'])} randomly sampled passed calls · 95% bound</p>"
            '<p class="catch-desc">the share of passed calls that may still break a rule</p></div>'
        )
    return (
        head
        + '<p class="lede">Violations were planted in the labelled calls, so the catch rate can '
        "be measured. Caught means the call failed or was sent for review.</p></div>"
        + f'<div class="catch-grid">{"".join(cells)}</div>'
        + f'<p class="sec-foot"><a class="go" href="{route("detection")}">Detection quality, '
        "calibration and cost</a></p></section>"
    )
