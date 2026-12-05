"""The Overview page: can Argus be trusted, how bad is it, and where to look first.

Order is deliberate. The health statement comes first because every number under it
depends on Argus working. Then the key figures (each opens the calls behind it) and the
verdict split. Then a ranked table of what needs attention next to the audit's health
and its trend within the period, and last how reliably Argus catches violations.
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
    audit_crumb,
    by_day,
    by_version,
    calls_with_critical,
    quality,
    review_reasons,
    rule_activity,
    rule_info,
    split_catch,
)
from voxassure.report.integrity import STATUS, checks, drift_check, status_banner
from voxassure.report.ui import (
    about,
    bar,
    chip,
    day_label,
    dot,
    empty,
    kpi,
    kpis,
    num,
    page_head,
    panel,
    pct,
    route,
    share,
    validated_tag,
)

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

TOP_RULES = 5
TOP_REASONS = 3


def overview_page(r: ReportInputs) -> str:
    return (
        '<section class="page page-overview" data-page="overview" '
        'aria-labelledby="overview-title">'
        + page_head(
            "overview",
            "Overview",
            "The state of this audit: how many calls need action, what to look at first, "
            "and whether Argus itself can be trusted. Every figure opens the calls behind it.",
            f"Audit · {audit_crumb(r)}",
        )
        + status_banner(r, compact=True)
        + _figures(r)
        + '<div class="grid-main"><div class="col">'
        + _attention(r)
        + '</div><div class="col">'
        + _health(r)
        + _period(r)
        + "</div></div>"
        + _detection(r)
        + "</section>"
    )


# --- key figures -----------------------------------------------------------------------------


def _figures(r: ReportInputs) -> str:
    s = r.statement
    total = s["calls_audited"]
    verdicts = s["verdicts"]
    failed, review, passed = verdicts["FAIL"], verdicts["ESCALATE"], verdicts["PASS"]
    critical_calls = calls_with_critical(r.verdicts)
    critical_findings = s["violations_by_severity"]["critical"]
    versions = by_version(r)
    q = quality(r)
    catches = {c.split: c for c in split_catch(q.recall_summary if q else None)}
    unseen, familiar = catches.get("heldout"), catches.get("dev")
    catch_tag = ""
    if unseen is not None:
        catch_value = pct(unseen.rate)
        catch_sub = f"at least {pct(unseen.low)} (95%)"
        if familiar is not None:
            catch_sub += f" · familiar {pct(familiar.rate)}"
        catch_tag = validated_tag(q is not None and q.validated)
    else:
        catch_value, catch_sub = "–", "no labels to measure against"
    cells = [
        kpi("Calls audited", num(total),
            f"{len(versions)} agent version{'s' * (len(versions) != 1)}"),
        kpi("Failed", num(failed), f"{share(failed, total)} broke a rule",
            route("calls", verdict="FAIL"), "bad"),
        kpi("Needs review", num(review), f"{share(review, total)} for a person to decide",
            route("calls", verdict="ESCALATE"), "warn"),
        kpi("Passed", num(passed), f"{share(passed, total)} of calls",
            route("calls", verdict="PASS"), "ok"),
        kpi("Critical", num(critical_calls),
            f"calls · {num(critical_findings)} violations", route("calls", severity="critical")),
        kpi("Caught, unseen phrasing", catch_value, escape(catch_sub),
            route("detection"), tag=catch_tag),
    ]  # fmt: skip
    return kpis(cells, "Audit figures") + _verdict_mix(total, failed, review, passed)


def _verdict_mix(total: int, failed: int, review: int, passed: int) -> str:
    """The verdict split as one bar, each part labelled with its share and opening its calls."""
    if not total:
        return ""
    parts = [("fail", "FAIL", "Failed", "Failed", failed),
             ("review", "ESCALATE", "Needs review", "Review", review),
             ("pass", "PASS", "Passed", "Passed", passed)]  # fmt: skip
    segs = []
    for cls, verdict, label, short, n in parts:
        if not n:
            continue
        part = share(n, total)
        inside = ""
        if n / total >= 0.08:  # wide enough to carry its label
            inside = f'<span class="mix-l" aria-hidden="true">{short} {part}</span>'
        segs.append(
            f'<a class="mix-seg seg-{cls}{" narrow" if n / total < 0.25 else ""}" '
            f'style="flex-grow:{n}" '
            f'href="{route("calls", verdict=verdict)}" title="{label}: {num(n)} calls ({part})">'
            f'{inside}<span class="sr">{label}: {num(n)} calls, {part}</span></a>'
        )
    return (
        '<nav class="mix" aria-label="Verdicts as a share of calls">'
        f'<div class="mix-bar">{"".join(segs)}</div></nav>'
    )


# --- what needs attention ----------------------------------------------------------------------


def _spark(values: tuple[int, ...]) -> str:
    if len(values) < 2 or not any(values):
        return '<span class="spark"></span>'
    top = max(values)
    bars = "".join(
        f'<i style="height:{max(8, round(v / top * 100))}%"></i>' if v else '<i class="zero"></i>'
        for v in values
    )
    return f'<span class="spark" aria-hidden="true">{bars}</span>'


def _row(href: str, kind: str, title: str, sub: str, figure: str, spark: str = "") -> str:
    return (
        f'<li><a class="issue" href="{href}"><span class="is-kind">{kind}</span>'
        f'<span class="is-main"><span class="is-title">{title}</span>'
        f'<span class="is-sub">{sub}</span></span>'
        f'<span class="is-spark">{spark}</span>'
        f'<span class="is-figure">{figure}</span><span class="chev" aria-hidden="true"></span>'
        "</a></li>"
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
            f"Agent {escape(alarm['version'])}: {pct(alarm['rate'])} of calls, against "
            f"{pct(alarm['baseline_rate'])} on {escape(drift['baseline'])}{escape(when)}"
        )
        figure = f"{ratio:.1f}×" if ratio else "new"
        rows.append(
            _row(
                route("calls", rule=alarm["rule"], version=alarm["version"]),
                chip("warn", "Got worse"),
                f'{escape(info.title)} <span class="mono muted">{escape(info.id)}</span>',
                sub,
                f'<span class="fig-n">{figure}</span><span class="fig-l">old rate</span>',
            )
        )
    return rows


def _rule_rows(activity: dict[str, RuleActivity], total: int) -> tuple[list[str], int]:
    broken = [a for a in activity.values() if a.violating]
    broken.sort(key=lambda a: (SEVERITY_RANK.get(a.info.severity, 3), -a.violating, a.info.id))
    rows = []
    for item in broken[:TOP_RULES]:
        info = item.info
        rows.append(
            _row(
                route("calls", rule=info.id),
                chip(info.severity, info.severity.capitalize()),
                f'{escape(info.title)} <span class="mono muted">{escape(info.id)}</span>',
                escape(LAYER_NAMES[info.layer]),
                f'<span class="fig-n">{num(item.violating)}</span>'
                f'<span class="fig-l">{share(item.violating, total)}</span>',
                _spark(item.by_day),
            )
        )
    return rows, len(broken)


def _review_row(r: ReportInputs) -> str:
    review = r.statement["verdicts"]["ESCALATE"]
    if not review:
        return ""
    reasons = review_reasons(r)[:TOP_REASONS]
    sub = " · ".join(f"{escape(info.id)} {num(n)}" for info, n in reasons)
    return _row(
        route("calls", verdict="ESCALATE"),
        chip("warn", "Review queue"),
        "Calls waiting for a person to decide",
        f"Most common reasons: {sub}" if sub else "",
        f'<span class="fig-n">{num(review)}</span><span class="fig-l">calls</span>',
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
                chip("warn", "Fail-closed"),
                "Some rules could not be checked",
                "Inputs they need were missing, so their calls were escalated: "
                + escape(", ".join(s["degraded_rules"])),
                "",
            )
        )
    rows += rule_rows
    review = _review_row(r)
    if review:
        rows.append(review)
    if not rows:
        body = empty("Nothing needs attention", "No rule was broken and no call is waiting.")
    else:
        body = (
            '<div class="list-head issue-head" aria-hidden="true"><span>Type</span>'
            '<span>Issue</span><span>By day</span><span class="num">Calls</span><span></span>'
            f'</div><ul class="issues">{"".join(rows)}</ul>'
        )
    more = (
        f'<a class="go" href="{route("rules")}">All {broken} rules with violations</a>'
        if broken > TOP_RULES
        else f'<a class="go" href="{route("rules")}">All rules</a>'
    )
    return panel(
        "Needs attention",
        body,
        pid="attention-title",
        sub="Behaviour changes first, then the most serious rules by calls affected, then "
        "the review queue.",
        flush=True,
        foot=more,
    )


# --- audit health and trend ------------------------------------------------------------------


def _health(r: ReportInputs) -> str:
    items = []
    for check in [*checks(r), drift_check(r)]:
        target = "agents" if check.key == "drift" else "checks"
        items.append(
            f'<li><a href="{route("integrity", tab=target)}">'
            f'{dot(check.kind, STATUS[check.kind])}<span class="h-title">{escape(check.title)}'
            f'</span><span class="h-result">{check.result}</span></a></li>'
        )
    return panel(
        "Audit health",
        f'<ul class="health-list">{"".join(items)}</ul>',
        pid="health-title",
        flush=True,
    )


def _mini(bucket: Bucket) -> str:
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
    body = []
    if days:
        rows = "".join(
            f'<li><span class="p-label">{escape(day_label(b.label))}</span>{_mini(b)}'
            f'<span class="p-n">{pct(b.fail_share, 0)}</span></li>'
            for b in days
        )
        body.append(f'<ul class="p-list">{rows}</ul>')
    else:
        body.append(
            '<p class="muted pad">Calls carry no start times, so there is no daily view.</p>'
        )
    if versions:
        version_rows = []
        for index, bucket in enumerate(versions):
            tags = []
            if index == 0 and len(versions) > 1:
                tags.append('<span class="tag">baseline</span>')
            if alarms.get(bucket.label):
                n = alarms[bucket.label]
                tags.append(f'<span class="tag warn">{n} rule{"s" * (n > 1)} worse</span>')
            version_rows.append(
                f'<li><a href="{route("calls", version=bucket.label)}">'
                f'<span class="p-label mono">{escape(bucket.label)}</span>{"".join(tags)}'
                f'<span class="p-sub">{num(bucket.calls)} calls</span>'
                f'<span class="p-n">{pct(bucket.fail_share)}</span></a></li>'
            )
        body.append(
            '<p class="sub-head">By agent version</p>'
            f'<ul class="p-list versions">{"".join(version_rows)}</ul>'
        )
    legend = (
        f'<span class="key">{dot("fail")}failed</span>'
        f'<span class="key">{dot("review")}needs review</span>'
    )
    return panel(
        "Failed share by day",
        "".join(body),
        pid="period-title",
        actions=legend,
        flush=True,
        foot=about(
            "Why there is no longer history",
            "<p>The report covers this audit only. Earlier audits are not stored in it, so "
            "trends are within the period: by day and by agent version.</p>",
        ),
    )


# --- how much does Argus catch? -----------------------------------------------------------------


def _detection(r: ReportInputs) -> str:
    s = r.statement
    unflagged = s["unflagged"]
    bound: dict[str, Any] | None = unflagged.get("bound")
    q = quality(r)
    catches = split_catch(q.recall_summary if q else None)
    link = f'<a class="go" href="{route("detection")}">Detection quality, calibration and cost</a>'
    live = _canary_row(r)
    if not catches:
        live_text = ""
        if r.canaries is not None:
            live_text = (
                f" The planted test calls still check the detectors on this run: "
                f"{r.canaries['caught']} of {r.canaries['planted']} caught."
            )
        return panel(
            "Detection reliability",
            empty(
                "Not measured on this batch",
                "This batch has no labels and this policy has no matching validation profile, "
                f"so the catch rate cannot be measured.{live_text} "
                f"{num(unflagged['sampled'])} randomly chosen passed calls are listed in "
                "out/review_sample.jsonl for people to check.",
            ),
            pid="catch-title",
            foot=link,
        )
    rows = []
    for c in catches:
        label, description = SPLIT_LABELS[c.split]
        rows.append(
            f'<tr><th scope="row"><span class="t-strong">{escape(label)}</span>'
            f'<span class="t-sub">{escape(description)}</span></th>'
            f'<td class="bar-cell">{bar(c.rate, "accent", c.low)}</td>'
            f'<td class="num"><strong>{pct(c.rate)}</strong></td>'
            f'<td class="num">{pct(c.low)}</td>'
            f'<td class="num">{num(c.caught)} / {num(c.planted)}</td></tr>'
        )
    if bound is not None:
        rows.append(
            '<tr><th scope="row"><span class="t-strong">Hidden among passed calls</span>'
            '<span class="t-sub">randomly sampled passed calls, checked against labels</span>'
            "</th><td></td>"
            f'<td class="num"><strong>≤ {pct(bound["upper_bound"])}</strong></td>'
            '<td class="num muted">upper bound</td>'
            f'<td class="num">{bound["violations_found"]} / '
            f"{num(bound['unflagged_sampled'])}</td></tr>"
        )
    rows.append(live)
    body = (
        '<div class="table-wrap"><table class="data"><thead><tr><th>Data</th>'
        '<th class="bar-cell">Caught</th><th class="num">Rate</th>'
        '<th class="num">95% lower bound</th><th class="num">Caught / planted</th></tr>'
        f"</thead><tbody>{''.join(rows)}</tbody></table></div>"
    )
    validated = q is not None and q.validated
    where = (
        f"Measured on the validation run of this exact policy ({num(q.calls)} labelled calls), "
        "because this batch has no labels. "
        if q is not None and validated
        else ""
    )
    return panel(
        "Detection reliability",
        body,
        pid="catch-title",
        tag=validated_tag(validated),
        sub=f"{where}Share of planted violations Argus caught (failed or sent for review), by "
        "how unfamiliar the wording was.",
        flush=True,
        foot=link,
    )


def _canary_row(r: ReportInputs) -> str:
    """The live check beside the measured rates: test calls planted in this very batch."""
    canaries = r.canaries
    if canaries is None or not canaries["planted"]:
        return ""
    rate = canaries["caught"] / canaries["planted"]
    held = canaries["deterministic_caught"] == canaries["deterministic_planted"]
    tone = "ok" if held else "bad"
    return (
        '<tr class="live-row"><th scope="row"><span class="t-strong">Planted test calls</span>'
        '<span class="t-sub">one per rule, mixed into this batch and removed before counting'
        "</span></th>"
        f'<td class="bar-cell">{bar(rate, tone)}</td>'
        f'<td class="num"><strong>{pct(rate)}</strong></td>'
        '<td class="num muted">this run</td>'
        f'<td class="num">{canaries["caught"]} / {canaries["planted"]}</td></tr>'
    )
