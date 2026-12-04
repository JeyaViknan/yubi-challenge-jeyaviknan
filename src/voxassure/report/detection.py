"""The Detection page: how well Argus detects, how the cascade decides, what it costs.

Each chart says what it measures and why it matters, and has its numbers one click away.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.fuzzy.curves import achieved_miss, calibration_turns, cost_recall, reliability
from voxassure.report.facts import SPLIT_LABELS, split_catch
from voxassure.report.svg import Axes, Marker, Series, legend, line_chart, nice_ticks, percent
from voxassure.report.ui import ci, empty, head, more, num, pct, table
from voxassure.schema import Tier

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs


def detection_page(r: ReportInputs) -> str:
    return (
        '<section class="page page-detection" data-page="detection" '
        'aria-labelledby="detection-title">'
        '<div class="page-head"><h1 id="detection-title">Detection</h1>'
        '<p class="lede">How reliably Argus finds violations, how it decides borderline '
        "language, and what human review costs.</p></div>" + _catch(r) + _cascade(r) + "</section>"
    )


# --- does Argus catch violations? -----------------------------------------------------------


def _catch_bar(rate: float, low: float) -> str:
    return (
        f'<span class="catch-bar"><i style="width:{rate * 100:.1f}%"></i>'
        f'<b style="left:{low * 100:.1f}%" title="95% lower bound"></b></span>'
    )


def _shift(name: str, familiar: float, unseen: float) -> str:
    points = (unseen - familiar) * 100
    if abs(points) < 0.05:
        return f"holds steady on {name}"
    direction = "falls" if points < 0 else "rises"
    return f"{direction} {abs(points):.1f} points on {name}"


def _catch(r: ReportInputs) -> str:
    s = r.statement
    title = "Does Argus catch violations?"
    exact, fuzzy = split_catch(s, ("exact",)), split_catch(s, ("fuzzy",))
    if not exact and not fuzzy:
        return head(title) + empty(
            "Not measured on this batch",
            "Catch rates need labelled calls with planted violations. This batch has none; "
            "the passed-call sample on the Integrity page is the check that works without "
            "labels.",
        )
    by_split = {c.split: c for c in exact}
    fuzzy_by_split = {c.split: c for c in fuzzy}
    rows = []
    for split in ("dev", "heldout", "redteam"):
        label, description = SPLIT_LABELS[split]
        cells = []
        for name, source in (("Exact rules", by_split), ("Language-model rules", fuzzy_by_split)):
            c = source.get(split)
            if c is None:
                cells.append(f'<div class="cr-cell"><span class="muted">{name}: –</span></div>')
                continue
            cells.append(
                f'<div class="cr-cell"><span class="cr-name">{name}</span>'
                f'{_catch_bar(c.rate, c.low)}<span class="cr-n">{pct(c.rate)}</span>'
                f'<span class="cr-sub">{num(c.caught)}/{num(c.planted)} · '
                f"≥ {pct(c.low)}</span></div>"
            )
        if all(split not in source for source in (by_split, fuzzy_by_split)):
            continue
        rows.append(
            f'<li class="cr-row"><div class="cr-split"><p class="cr-label">{escape(label)}</p>'
            f'<p class="cr-desc">{escape(description)}</p></div>{"".join(cells)}</li>'
        )
    shifts = []
    for name, source in (("exact rules", by_split), ("language-model rules", fuzzy_by_split)):
        if "dev" in source and "heldout" in source:
            shifts.append(_shift(name, source["dev"].rate, source["heldout"].rate))
    gap = (
        f'<p class="interpret">From familiar to unseen phrasing, the catch rate '
        f"{' and '.join(shifts)}. That difference is the estimate of how Argus does on wording "
        "it was not built around.</p>"
        if shifts
        else ""
    )
    return (
        head(
            title,
            "Share of planted violations caught (failed or sent for review), by how unfamiliar "
            "the calls were. The tick on each bar is the 95% lower bound.",
        )
        + f'<ul class="cr-list">{"".join(rows)}</ul>{gap}'
    )


# --- the cascade ---------------------------------------------------------------------------


def _t3_share(r: ReportInputs) -> float | None:
    fuzzy = {rule.id for rule in r.policy.fuzzy_rules}
    applicable = [v for v in r.verdicts if fuzzy & set(v.rules_evaluated)]
    if not applicable:
        return None
    reviewed = sum(1 for v in applicable if any(f.tier is Tier.T3 for f in v.findings))
    return reviewed / len(applicable)


def _cascade(r: ReportInputs) -> str:
    cascade = r.policy.cascade
    rules = r.policy.fuzzy_rules
    title = "How borderline language is decided"
    if cascade is None or not rules:
        return head(title) + empty("No language-model rules", "This pack has only exact rules.")
    review = r.statement["review"]
    share = _t3_share(r)
    names = ", ".join(rule.title.lower() for rule in rules)
    flow = (
        '<ol class="flow">'
        '<li><p class="flow-step">1 · Cue words</p><p>A lexicon of phrases in English, Hindi '
        "and Tamil (romanised) marks likely trouble.</p></li>"
        '<li><p class="flow-step">2 · Classifier</p><p>A per-rule model scores each agent turn. '
        "Clear scores pass or fail on the spot.</p></li>"
        '<li><p class="flow-step">3 · Review</p><p>Scores in the band between go to a person '
        f"(or an LLM judge if configured). This batch: {num(review['judge_requests'])} turns, "
        f"{pct(share) if share is not None else '–'} of the calls these rules apply to.</p></li>"
        "</ol>"
    )
    curve = cost_recall(cascade, rules, calibration_turns(cascade, rules))
    thresholds = [
        [
            f'{escape(rule.title)} <span class="mono muted">{escape(rule.id)}</span>',
            f"{rule.alpha:g}",
            f"{cascade.models[rule.id].clear_below:.4f}",
            f"{cascade.models[rule.id].fail_at:.4f}",
            f"{num(cascade.models[rule.id].calibration_positives)} / "
            f"{num(cascade.models[rule.id].calibration_negatives)}",
        ]
        for rule in rules
    ]
    tokens = review["judge_tokens_per_day_estimate"]
    return (
        head(
            title,
            f"Used for rules no keyword list can check reliably: {escape(names)}.",
        )
        + flow
        + more(
            "Thresholds per rule",
            table(
                [
                    "Rule",
                    "Target miss rate α",
                    "Pass below",
                    "Fail at",
                    "Calibration turns (violating / clean)",
                ],
                thresholds,
                numeric={1, 2, 3, 4},
            )
            + '<p class="note muted">The pass threshold is split-conformal: if new violations '
            "resemble the calibration set, at most α of them score below it. New phrasing breaks "
            "that assumption, which is why planted test calls and drift alarms back it up.</p>",
        )
        + '<div class="charts">'
        + _cost_recall_chart(r, curve)
        + _reliability_chart(r)
        + "</div>"
        + _miss(r)
        + head(
            "Review cost",
            "",
            level=3,
        )
        + f'<p class="interpret">{pct(review["escalated_share"])} of calls in this batch ended '
        f"in review. If an LLM judge took the review band, it would need about "
        f"{num(tokens['tokens'])} tokens a day at {num(tokens['calls_per_day'])} calls "
        f"({escape(tokens['method'])}).</p>"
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
    return (
        '<figure class="chart-card"><p class="fig-title">What a stricter target costs</p>'
        f"{keys}{chart}<figcaption><strong>Why it matters:</strong> lowering the target miss "
        "rate α catches more but sends more calls to people. Measured on calibration calls "
        "scored by models that never saw their phrasing family, so it reflects unfamiliar "
        f"wording.{_operating_point(curve, alphas)}</figcaption>"
        + more(
            f"Values ({num(calls)} calibration calls, {num(planted)} violating turns)",
            table(headers, rows, numeric=set(range(len(headers)))),
        )
        + "</figure>"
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
    return (
        '<figure class="chart-card"><p class="fig-title">Can a score be read as a probability?'
        f"</p>{keys}{chart}<figcaption><strong>Why it matters:</strong> points on the dashed "
        "line would mean a score of 0.8 is an 80% chance of a violation."
        f"{_calibration_reading(bins)} Argus relies only on the ranking, through the "
        "thresholds, not on the score as a probability.</figcaption>"
        + more(
            "Values",
            table(
                ["Score bin", "Turns", "Mean score", "Violations [95% CI]"], rows, numeric={1, 2, 3}
            ),
        )
        + "</figure>"
    )


def _miss(r: ReportInputs) -> str:
    if r.metrics is None:
        return ""
    rows = [
        [
            escape(SPLIT_LABELS.get(row["split"], (row["split"], ""))[0]),
            ", ".join(f"{a:g}" for a in row["alpha"]),
            f"{num(row['missed'])} of {num(row['planted'])}",
            f'{pct(row["miss_rate"])} <span class="ci">{ci(row["miss_rate_ci95"])}</span>',
        ]
        for row in achieved_miss(r.metrics, r.policy.fuzzy_rules)
    ]
    return head(
        "Target against achieved miss rate",
        "A miss is a planted violation with no finding at all. With few planted violations "
        "the range is wide; the range, not the point, is the claim.",
        level=3,
    ) + table(["Data", "Target α", "Missed", "Miss rate [95% CI]"], rows, numeric={2, 3})
