"""The Detection page: how well Argus detects, how the cascade decides, what it costs.

Four tabs share one header and key-figure strip: catch rate by how unfamiliar the wording
was, the cascade and its thresholds, calibration against review cost, and the target miss
rate against the achieved one. Each chart says what it measures and why it matters, and
has its numbers one click away.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.fuzzy.curves import achieved_miss, calibration_turns, cost_recall, reliability
from voxassure.report.facts import (
    SPLIT_LABELS,
    Quality,
    SplitCatch,
    audit_crumb,
    quality,
    split_catch,
)
from voxassure.report.sources import source_panel
from voxassure.report.svg import Axes, Marker, Series, legend, line_chart, nice_ticks, percent
from voxassure.report.ui import (
    about,
    bar,
    ci,
    empty,
    kpi,
    kpis,
    more,
    num,
    page_head,
    panel,
    pct,
    table,
    tabs,
    validated_tag,
)
from voxassure.schema import Tier

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

CATCH_FIGURES = (
    ("dev", "Caught, familiar phrasing"),
    ("heldout", "Caught, unseen phrasing"),
    ("redteam", "Caught, attacks"),
)
NOT_MEASURED = (
    "Catch rates need labelled calls with planted violations. This batch has none and the "
    "policy has no matching validation profile; the planted test calls above still show "
    "whether the detectors work on this run."
)


def detection_page(r: ReportInputs) -> str:
    has_cascade = r.policy.cascade is not None and bool(r.policy.fuzzy_rules)
    items = [("catch", "Catch rate", _catch(r)), ("cascade", "Cascade", _cascade(r))]
    if has_cascade:
        items.append(("calibration", "Calibration and cost", _calibration(r)))
    q = quality(r)
    if q is not None and has_cascade:
        items.append(("miss", "Miss rate", _miss(r, q)))
    return (
        '<section class="page page-detection" data-page="detection" '
        'aria-labelledby="detection-title">'
        + page_head(
            "detection",
            "Detection",
            "How reliably Argus finds violations, how it decides borderline language, and "
            "what human review costs.",
            f"Audit · {audit_crumb(r)}",
        )
        + _figures(r)
        + tabs("detection", items)
        + "</section>"
    )


def _t3_share(r: ReportInputs) -> float | None:
    fuzzy = {rule.id for rule in r.policy.fuzzy_rules}
    applicable = [v for v in r.verdicts if fuzzy & set(v.rules_evaluated)]
    if not applicable:
        return None
    reviewed = sum(1 for v in applicable if any(f.tier is Tier.T3 for f in v.findings))
    return reviewed / len(applicable)


def _figures(r: ReportInputs) -> str:
    s = r.statement
    q = quality(r)
    tag = validated_tag(q is not None and q.validated)
    pooled = {c.split: c for c in split_catch(q.recall_summary if q else None)}
    cells = []
    for split, label in CATCH_FIGURES:
        c = pooled.get(split)
        if c is None:
            cells.append(kpi(label, "–", "not measured on this batch"))
            continue
        cells.append(
            kpi(
                label,
                pct(c.rate),
                f"≥ {pct(c.low)} at 95% · {num(c.caught)}/{num(c.planted)}",
                tag=tag,
            )
        )
    gap = _gap(pooled)
    cells.append(kpi("Familiar to unseen", gap[0], gap[1], tag=tag if pooled else ""))
    review = s["review"]
    share = _t3_share(r)
    cells.append(
        kpi(
            "Calls ending in review",
            pct(review["escalated_share"]),
            f"{num(review['judge_requests'])} turns sent to review",
        )
    )
    cells.append(
        kpi(
            "Review band share",
            pct(share) if share is not None else "–",
            "of calls the language-model rules apply to"
            if share is not None
            else "no language-model rule applies",
        )
    )
    return kpis(cells, "Detection figures")


def _gap(pooled: dict[str, SplitCatch]) -> tuple[str, str]:
    """The change in catch rate from familiar to unseen phrasing, over all rules (the same
    pooled rates as the figures beside it; the Catch rate tab splits it by rule layer)."""
    if "dev" not in pooled or "heldout" not in pooled:
        return "–", "needs familiar and unseen labelled calls"
    points = (pooled["heldout"].rate - pooled["dev"].rate) * 100
    if abs(points) < 0.05:
        return "no change", "catch rate, all rules"
    sign = "−" if points < 0 else "+"
    return f"{sign}{abs(points):.1f} pts", "catch rate, all rules"


# --- does Argus catch violations? -----------------------------------------------------------


def _shift(name: str, familiar: float, unseen: float) -> str:
    points = (unseen - familiar) * 100
    if abs(points) < 0.05:
        return f"holds steady on {name}"
    direction = "falls" if points < 0 else "rises"
    return f"{direction} {abs(points):.1f} points on {name}"


def _catch(r: ReportInputs) -> str:
    q = quality(r)
    summary = q.recall_summary if q is not None else None
    exact, fuzzy = split_catch(summary, ("exact",)), split_catch(summary, ("fuzzy",))
    if not exact and not fuzzy:
        return source_panel(r) + panel(
            "Catch rate by data split",
            empty("Not measured on this batch", NOT_MEASURED),
            pid="catch-rate-title",
        )
    validated = q is not None and q.validated
    by_split = {c.split: c for c in exact}
    fuzzy_by_split = {c.split: c for c in fuzzy}
    rows = []
    for split in ("dev", "heldout", "redteam"):
        if all(split not in source for source in (by_split, fuzzy_by_split)):
            continue
        label, description = SPLIT_LABELS[split]
        first = True
        for name, source in (("Exact rules", by_split), ("Language-model rules", fuzzy_by_split)):
            head = (
                f'<th scope="rowgroup" rowspan="2"><span class="t-strong">{escape(label)}</span>'
                f'<span class="t-sub">{escape(description)}</span></th>'
                if first
                else ""
            )
            first = False
            c = source.get(split)
            if c is None:
                rows.append(
                    f'<tr class="{"group-start" if head else ""}">{head}<td>{name}</td>'
                    '<td class="bar-cell"></td><td class="num muted" colspan="3">'
                    "no planted violations</td></tr>"
                )
                continue
            rows.append(
                f'<tr class="{"group-start" if head else ""}">{head}<td>{name}</td>'
                f'<td class="bar-cell">{bar(c.rate, "accent", c.low)}</td>'
                f'<td class="num"><strong>{pct(c.rate)}</strong></td>'
                f'<td class="num">{pct(c.low)}</td>'
                f'<td class="num">{num(c.caught)} / {num(c.planted)}</td></tr>'
            )
    shifts = []
    for name, source in (("exact rules", by_split), ("language-model rules", fuzzy_by_split)):
        if "dev" in source and "heldout" in source:
            shifts.append(_shift(name, source["dev"].rate, source["heldout"].rate))
    gap = (
        f'<p class="callout">From familiar to unseen phrasing, the catch rate '
        f"{' and '.join(shifts)}. That difference is the estimate of how Argus does on wording "
        "it was not built around.</p>"
        if shifts
        else ""
    )
    body = (
        '<div class="table-wrap"><table class="data catch-table"><thead><tr><th>Data</th>'
        '<th>Rules</th><th class="bar-cell">Caught</th><th class="num">Rate</th>'
        '<th class="num">95% lower bound</th><th class="num">Caught / planted</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )
    where = (
        "Measured on the validation run of this exact policy, not on this batch. "
        if validated
        else ""
    )
    return source_panel(r) + panel(
        "Catch rate by data split",
        body,
        pid="catch-rate-title",
        tag=validated_tag(validated),
        sub=f"{where}Share of planted violations caught (failed or sent for review). The tick "
        "on each bar is the 95% lower bound.",
        flush=True,
        foot=gap
        + about(
            "How the catch rate is measured",
            "<p>Labelled calls carry planted violations. A violation counts as caught when its "
            "call failed or was sent for review for that rule. Familiar phrasing comes from the "
            "families used to build the rules; unseen phrasing from held-out families never "
            "used to build or tune; attacks from red-team families written to evade detection. "
            "The lower bound is a Wilson 95% interval, so small splits get wide ranges.</p>",
        ),
    )


# --- the cascade ---------------------------------------------------------------------------


def _cascade(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    rules = r.policy.fuzzy_rules
    if cascade is None or not rules:
        return panel(
            "How borderline language is decided",
            empty("No language-model rules", "This pack has only exact rules."),
            pid="cascade-title",
        )
    review = r.statement["review"]
    share = _t3_share(r)
    names = ", ".join(rule.title.lower() for rule in rules)
    decided: dict[tuple[str, Tier], int] = {}
    for verdict in r.verdicts:
        for finding in verdict.findings:
            key = (finding.rule, finding.tier)
            decided[key] = decided.get(key, 0) + 1
    on_the_spot = sum(n for (_, tier), n in decided.items() if tier is Tier.T2)
    flow = (
        '<ol class="stepper">'
        '<li><span class="step-n">1</span><div><p class="step-title">Cue words</p><p>A lexicon '
        "of phrases in English, Hindi and Tamil (romanised) marks likely trouble.</p></div></li>"
        '<li><span class="step-n">2</span><div><p class="step-title">Classifier</p><p>A '
        "per-rule model scores each agent turn. Clear scores pass or fail on the spot. This "
        f"batch: {num(on_the_spot)} turns failed on the spot.</p></div></li>"
        '<li><span class="step-n">3</span><div><p class="step-title">Review</p><p>Scores in '
        "the band between go to a person (or an LLM judge if configured). This batch: "
        f"{num(review['judge_requests'])} turns, "
        f"{pct(share) if share is not None else '–'} of the calls these rules apply to.</p>"
        "</div></li></ol>"
    )
    thresholds = [
        [
            f'<span class="t-strong">{escape(rule.title)}</span>'
            f'<span class="t-sub mono">{escape(rule.id)}</span>',
            _band(cascade.models[rule.id].clear_below, cascade.models[rule.id].fail_at),
            f"{rule.alpha:g}",
            f"{cascade.models[rule.id].clear_below:.4f}",
            f"{cascade.models[rule.id].fail_at:.4f}",
            f"{num(decided.get((rule.id, Tier.T2), 0))} / "
            f"{num(decided.get((rule.id, Tier.T3), 0))}",
            f"{num(cascade.models[rule.id].calibration_positives)} / "
            f"{num(cascade.models[rule.id].calibration_negatives)}",
        ]
        for rule in rules
    ]
    return panel(
        "How borderline language is decided",
        flow,
        pid="cascade-title",
        sub=f"Used for rules no keyword list can check reliably: {escape(names)}.",
    ) + panel(
        "Thresholds per rule",
        table(
            [
                "Rule",
                "Score bands, 0 to 1",
                "Target miss rate α",
                "Pass below",
                "Fail at",
                "This batch: failed / to review",
                "Calibration turns (violating / clean)",
            ],
            thresholds,
            numeric={2, 3, 4, 5, 6},
        ),
        pid="thresholds-title",
        actions=BAND_KEY,
        flush=True,
        foot=about(
            "Why the pass threshold is trusted",
            "<p>The pass threshold is split-conformal: if new violations resemble the "
            "calibration set, at most α of them score below it. New phrasing breaks that "
            "assumption, which is why planted test calls and drift alarms back it up.</p>",
        ),
    )


BAND_KEY = (
    '<span class="g-scale">'
    + "".join(
        f'<span class="g-key"><i class="{cls}"></i>{label}</span>'
        for cls, label in (("g-clear", "clear"), ("g-review", "review"), ("g-fail", "violation"))
    )
    + "</span>"
)


def _band(low: float, high: float) -> str:
    """The three score bands of a rule on one 0-1 track: the same strip the Calls page uses
    to place a finding's score."""
    zones = (("g-clear", 0.0, low), ("g-review", low, high), ("g-fail", high, 1.0))
    parts = "".join(
        f'<span class="g-zone {cls}" style="left:{start * 100:.1f}%;'
        f'width:{max(0.0, end - start) * 100:.1f}%"></span>'
        for cls, start, end in zones
    )
    return (
        f'<span class="g-track band-mini" role="img" aria-label="clear below {low:.2f}, review '
        f'between, violation from {high:.2f}">{parts}</span>'
    )


# --- calibration and cost ------------------------------------------------------------------


def _calibration(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    assert cascade is not None
    rules = r.policy.fuzzy_rules
    curve = cost_recall(cascade, rules, calibration_turns(cascade, rules))
    review = r.statement["review"]
    tokens = review["judge_tokens_per_day_estimate"]
    cost = panel(
        "Review cost",
        f'<p class="callout">{pct(review["escalated_share"])} of calls in this batch ended in '
        "review. If an LLM judge took the review band, it would need about "
        f"{num(tokens['tokens'])} tokens a day at {num(tokens['calls_per_day'])} calls "
        f"({escape(tokens['method'])}).</p>",
        pid="review-cost-title",
    )
    return (
        '<div class="charts">'
        + _cost_recall_chart(r, curve)
        + _reliability_chart(r)
        + "</div>"
        + cost
    )


def _cost_recall_chart(r: ReportInputs, curve: list[dict[str, Any]]) -> str:
    alphas = {rule.alpha for rule in r.policy.fuzzy_rules}
    usable = [p for p in curve if p["recall"] is not None]
    points = [(p["t3_call_share"], p["recall"]) for p in usable]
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
        Marker(p["t3_call_share"], p["recall"], f"chosen α {p['alpha']:g}", "s1")
        for p in curve
        if p["alpha"] in alphas and p["recall"] is not None
    ]
    share = _t3_share(r)
    summary = r.statement.get("recall_summary")
    if share is not None and summary and summary["fuzzy"]["recall_caught"] is not None:
        recall = float(summary["fuzzy"]["recall_caught"])
        markers.append(Marker(share, max(recall, y_min), "this batch", "s2"))
    chart = line_chart(
        "Review cost against catch rate, one point per target miss rate",
        Axes((0.0, 1.0), (y_min, 1.0), (0, 0.25, 0.5, 0.75, 1.0), nice_ticks(y_min, 1.0),
             "share of calls with a turn sent to review", "violations caught", percent, percent),
        [Series("calibration", points, "s1", labels)],
        markers,
    )  # fmt: skip
    keys = legend(
        [("s1", "calibration calls, one point per α"), ("ring1", "chosen"),
         ("ring", "this batch")]
    )  # fmt: skip
    rows = [
        [f"{p['alpha']:g}", pct(p["t3_call_share"]), pct(p["recall"])]
        + [f"{p['clear_below'][rule.id]:.4f}" for rule in r.policy.fuzzy_rules]
        for p in curve
    ]
    headers = ["α", "Calls to review", "Caught"] + [
        f"{escape(rule.id)} pass below" for rule in r.policy.fuzzy_rules
    ]
    planted = curve[0]["planted"] if curve else 0
    calls = curve[0]["calls"] if curve else 0
    return panel(
        "What a stricter target costs",
        f'{keys}{chart}<p class="caption"><strong>Why it matters:</strong> lowering the '
        "target miss rate α catches more but sends more calls to people. Measured on "
        "calibration calls scored by models that never saw their phrasing family, so it "
        f"reflects unfamiliar wording.{_operating_point(curve, alphas)}</p>",
        cls="chart-panel",
        foot=more(
            f"Values ({num(calls)} calibration calls, {num(planted)} violating turns)",
            table(headers, rows, numeric=set(range(len(headers))), cls="compact"),
        ),
    )


def _operating_point(curve: list[dict[str, Any]], alphas: set[float]) -> str:
    chosen = [p for p in curve if p["alpha"] in alphas and p["recall"] is not None]
    if not chosen:
        return ""
    p = chosen[0]
    return (
        f" At the chosen α {p['alpha']:g}, {pct(p['t3_call_share'])} of these calls go to "
        f"review and {pct(p['recall'])} of their violations are caught."
    )


def _calibration_reading(bins: list[dict[str, Any]]) -> str:
    """One sentence on where scores and real rates part, from the bins themselves."""
    off = [b for b in bins if abs(b["observed"] - b["mean_score"]) > 0.1]
    if not off:
        return " Here every bin is within 10 points of the line."
    over = sum(1 for b in off if b["observed"] < b["mean_score"])
    direction = "overstate" if over * 2 >= len(off) else "understate"
    low = min(b["bin"][0] for b in off)
    high = max(b["bin"][1] for b in off)
    return (
        f" Here scores {direction} the real rate by more than 10 points in {len(off)} of "
        f"{len(bins)} bins, between {low:.1f} and {high:.1f}."
    )


def _reliability_chart(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    assert cascade is not None
    bins = reliability(cascade, r.policy.fuzzy_rules)
    points = [(b["mean_score"], b["observed"]) for b in bins]
    labels = [f"n={b['turns']}" for b in bins]
    ticks = (0, 0.25, 0.5, 0.75, 1.0)
    chart = line_chart(
        "Classifier score against the real share of violations",
        Axes((0.0, 1.0), (0.0, 1.0), ticks, ticks, "classifier score (bin average)",
             "turns that really were violations", percent, percent),
        [Series("", [(0.0, 0.0), (1.0, 1.0)], "ref", line=True),
         Series("calibration turns", points, "s2", labels)],
    )  # fmt: skip
    keys = legend([("s2", "calibration turns in 10 score bins"), ("ref", "score = probability")])
    rows = [
        [f"{b['bin'][0]:.1f}–{b['bin'][1]:.1f}", num(b["turns"]), f"{b['mean_score']:.3f}",
         f"{pct(b['observed'])} <span class=\"ci\">{ci(b['observed_ci95'])}</span>"]
        for b in bins
    ]  # fmt: skip
    return panel(
        "Can a score be read as a probability?",
        f'{keys}{chart}<p class="caption"><strong>Why it matters:</strong> points on the '
        "dashed line would mean a score of 0.8 is an 80% chance of a violation."
        f"{_calibration_reading(bins)} Argus relies only on the ranking, through the "
        "thresholds, not on the score as a probability.</p>",
        cls="chart-panel",
        foot=more(
            "Values",
            table(
                ["Score bin", "Turns", "Mean score", "Violations [95% CI]"],
                rows,
                numeric={1, 2, 3},
                cls="compact",
            ),
        ),
    )


# --- target against achieved miss rate -----------------------------------------------------


def _miss(r: ReportInputs, q: Quality) -> str:
    rows = [
        [
            escape(SPLIT_LABELS.get(row["split"], (row["split"], ""))[0]),
            ", ".join(f"{a:g}" for a in row["alpha"]),
            f"{num(row['missed'])} of {num(row['planted'])}",
            f'{pct(row["miss_rate"])} <span class="ci">{ci(row["miss_rate_ci95"])}</span>',
        ]
        for row in achieved_miss({"rules": q.rules}, r.policy.fuzzy_rules)
    ]
    return panel(
        "Target against achieved miss rate",
        table(["Data", "Target α", "Missed", "Miss rate [95% CI]"], rows, numeric={2, 3}),
        pid="miss-title",
        tag=validated_tag(q.validated),
        sub="A miss is a planted violation with no finding at all, for the language-model rules.",
        flush=True,
        foot=about(
            "Reading the range",
            "<p>With few planted violations the range is wide; the range, not the point, is "
            "the claim. The target α holds only when new violations resemble the calibration "
            "set, so unseen phrasing and attacks may exceed it.</p>",
        ),
    )
