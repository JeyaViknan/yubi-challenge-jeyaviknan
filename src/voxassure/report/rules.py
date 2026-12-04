"""The Rules page: every rule with its impact and detection quality, details on demand.

Default columns answer "how many calls broke it" and "can I trust the detector"
(coverage = caught by FAIL or review, precision = FAIL precision). Expanding a rule shows
recall, F1, Wilson intervals and confusion counts per data split, the regulation it
cites, calibration for language-model rules, and example evidence linking to the turn.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.policy.dsl import FuzzyRule
from voxassure.report.facts import LAYER_NAMES, SPLIT_LABELS, RuleActivity, rule_activity
from voxassure.report.ui import ci, dot, empty, link, num, pct, route, share, table
from voxassure.schema import Finding, Outcome, Verdict

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

SPLITS = ("all", "dev", "heldout", "redteam")
EXAMPLES = 4
QUOTE_CHARS = 220


def _splits(r: ReportInputs) -> list[str]:
    if r.metrics is None:
        return []
    present = {split for scores in r.metrics["rules"].values() for split in scores}
    return [split for split in SPLITS if split in present]


def _by_split(values: dict[str, str]) -> str:
    return "".join(
        f'<span class="by-split" data-split="{split}">{text}</span>'
        for split, text in values.items()
    )


def _metric_cells(r: ReportInputs, rule: str) -> tuple[str, str]:
    splits = _splits(r)
    if not splits:
        na = '<span class="na" title="needs labelled calls">–</span>'
        return na, na
    scores = r.metrics["rules"].get(rule, {}) if r.metrics else {}
    coverage: dict[str, str] = {}
    precision: dict[str, str] = {}
    for split in splits:
        part = scores.get(split)
        either = part["fail_or_escalate"] if part else None
        fail = part["fail"] if part else None
        if either is None or either["tp"] + either["fn"] == 0:
            coverage[split] = '<span class="na" title="no planted violations here">–</span>'
        else:
            coverage[split] = _meter(either["recall"])
        if fail is None or fail["precision"] is None:
            precision[split] = '<span class="na" title="nothing failed here">–</span>'
        else:
            precision[split] = pct(fail["precision"])
    return _by_split(coverage), _by_split(precision)


def _meter(value: float) -> str:
    level = "ok" if value >= 0.95 else "warn" if value >= 0.8 else "bad"
    return (
        f'<span class="meter {level}"><i style="width:{value * 100:.1f}%"></i></span>'
        f'<span class="meter-n">{pct(value)}</span>'
    )


def rules_page(r: ReportInputs) -> str:
    activity = rule_activity(r)
    splits = _splits(r)
    pack = r.statement["policy"]
    total = r.statement["calls_audited"]
    toolbar = ['<div class="toolbar" role="group" aria-label="Rule filters">']
    if splits:
        buttons = "".join(
            f'<button type="button" data-split="{s}" '
            f'aria-pressed="{"true" if s == "all" else "false"}">'
            f"{escape(SPLIT_LABELS[s][0])}</button>"
            for s in splits
        )
        toolbar.append(f'<div class="seg" id="rule-split" aria-label="Data split">{buttons}</div>')
    toolbar.append(
        '<label><span class="sr">Severity</span><select id="rule-severity">'
        '<option value="">Any severity</option><option value="critical">Critical</option>'
        '<option value="major">Major</option><option value="minor">Minor</option></select></label>'
        '<label><span class="sr">Detection layer</span><select id="rule-layer">'
        '<option value="">Any detection layer</option>'
        + "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in LAYER_NAMES.items())
        + "</select></label>"
        '<label class="toggle"><input type="checkbox" id="rule-active"> Only rules with '
        "violations</label>"
        '<span class="toolbar-count" id="rule-count" aria-live="polite"></span></div>'
    )
    metric_note = (
        "Coverage: share of planted violations Argus caught (failed or sent for review). "
        "Precision: share of failures that were real."
        if splits
        else "Coverage and precision need labelled calls; this batch has none."
    )
    rows = "".join(_rule_row(r, item, total) for item in activity.values())
    outside = sum(1 for item in activity.values() if item.info.layer == "system")
    extra = f", plus {outside} of Argus's own input checks" if outside else ""
    unevaluated = (r.metrics or {}).get("unevaluated_rules") or []
    note = (
        f'<p class="note warn-text">Labelled but not in this pack, so not evaluated: '
        f"{escape(', '.join(unevaluated))}.</p>"
        if unevaluated
        else ""
    )
    return (
        '<section class="page page-rules" data-page="rules" aria-labelledby="rules-title">'
        '<div class="page-head"><h1 id="rules-title">Rules</h1>'
        f'<p class="lede">The {len(r.policy.rules)} rules of pack {escape(pack["pack"])} '
        f"{escape(pack['version'])}{extra}. Open a rule for its full statistics, the "
        "regulation it cites and example evidence.</p></div>"
        + "".join(toolbar)
        + '<div class="rule-table" id="rule-table">'
        '<div class="rt-head" aria-hidden="true"><span>Rule</span><span>Severity</span>'
        '<span class="num">Calls affected</span><span>Coverage</span>'
        '<span class="num">Precision</span><span></span></div>'
        f"{rows}</div>"
        + empty("No rules match", "Change the severity or layer filter to see more rules.").replace(
            'class="empty"', 'class="empty" id="rules-empty" hidden', 1
        )
        + f'<p class="note muted">{escape(metric_note)}</p>{note}</section>'
    )


def _rule_row(r: ReportInputs, item: RuleActivity, total: int) -> str:
    info = item.info
    coverage, precision = _metric_cells(r, info.id)
    affected = (
        f'<span class="cell-n">{num(item.violating)}</span>'
        f'<span class="cell-sub">{share(item.violating, total)}</span>'
        if item.violating
        else '<span class="cell-n muted">0</span>'
    )
    if item.uncertain:
        affected += f'<span class="cell-sub">+{num(item.uncertain)} to review</span>'
    detail_id = f"rule-{escape(info.id)}"
    active = 1 if item.violating or item.uncertain else 0
    return (
        f'<div class="rt-row" data-rule="{escape(info.id)}" '
        f'data-severity="{escape(info.severity)}" data-layer="{escape(info.layer)}" '
        f'data-active="{active}">'
        f'<button type="button" class="rt-sum" aria-expanded="false" aria-controls="{detail_id}">'
        f'<span class="rt-rule"><span class="rt-title">{escape(info.title)}</span>'
        f'<span class="rt-meta"><span class="mono">{escape(info.id)}</span> · '
        f"{escape(LAYER_NAMES[info.layer])}</span></span>"
        f'<span class="rt-sev">{dot(info.severity)}{escape(info.severity)}</span>'
        f'<span class="num rt-affected">{affected}</span>'
        f'<span class="rt-cov">{coverage}</span>'
        f'<span class="num">{precision}</span>'
        '<span class="chev" aria-hidden="true"></span></button>'
        f'<div class="rt-detail" id="{detail_id}" hidden>{_detail(r, item)}</div></div>'
    )


def _detail(r: ReportInputs, item: RuleActivity) -> str:
    info = item.info
    facts = [("Regulation", escape(info.cite) or "Argus's own check, not a regulation")]
    if info.hint:
        facts.append(("Expected agent behaviour", escape(info.hint)))
    facts.append(("Detected by", escape(LAYER_NAMES[info.layer])))
    compiled = r.policy.rule(info.id)
    if compiled is not None and isinstance(compiled.spec, FuzzyRule) and r.policy.cascade:
        model = r.policy.cascade.models[info.id]
        facts.append(
            (
                "Calibration",
                f"Scores below {model.clear_below:.3f} pass, at or above {model.fail_at:.3f} "
                f"fail, between go to review. Target miss rate α = {compiled.spec.alpha:g} "
                f"from {num(model.calibration_positives)} violating and "
                f"{num(model.calibration_negatives)} clean calibration turns.",
            )
        )
    facts.append(
        (
            "In this audit",
            f"evaluated on {num(item.evaluated)} calls · broken in {num(item.violating)} · "
            f"uncertain only in {num(item.uncertain)}",
        )
    )
    fact_html = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in facts)
    parts = [f'<dl class="facts">{fact_html}</dl>', _stats(r, info.id), _examples(r, info.id)]
    if item.violating or item.uncertain:
        parts.append(
            '<p class="sec-foot">'
            + link("calls", f"Open every call with a finding on {info.id}", rule=info.id)
            + "</p>"
        )
    return "".join(parts)


def _counts(part: dict[str, Any]) -> str:
    return f'<span class="mono">{part["tp"]}/{part["fp"]}/{part["fn"]}/{part["tn"]}</span>'


def _stats(r: ReportInputs, rule: str) -> str:
    if r.metrics is None or rule not in r.metrics["rules"]:
        return ""
    scores = r.metrics["rules"][rule]
    rows = []
    for split in SPLITS:
        part = scores.get(split)
        if part is None:
            continue
        fail, either = part["fail"], part["fail_or_escalate"]
        rows.append(
            [
                escape(SPLIT_LABELS[split][0]),
                num(fail["tp"] + fail["fn"]),
                f'{pct(either["recall"])} <span class="ci">{ci(either["recall_ci95"])}</span>',
                pct(fail["recall"]),
                f'{pct(fail["precision"])} <span class="ci">{ci(fail["precision_ci95"])}</span>',
                pct(fail["f1"]),
                pct(part.get("turn_localisation")),
                _counts(fail),
                _counts(either),
            ]
        )
    headers = [
        "Data", "Planted", "Caught (fail or review)", "Fail recall", "Fail precision", "F1",
        "Right turn", "Fail TP/FP/FN/TN", "Fail or review TP/FP/FN/TN",
    ]  # fmt: skip
    return (
        '<h4 class="minor-head">Detection statistics</h4>'
        + table(headers, rows, numeric={1, 2, 3, 4, 5, 6})
        + '<p class="note muted">Per (call, rule) on labelled calls where the rule applies. '
        "Ranges are Wilson 95% intervals. Right turn: share of caught violations pinned to "
        "the labelled turn.</p>"
    )


def _quote(text: str, span: tuple[int, int] | None) -> str:
    if span is None:
        clipped = text if len(text) <= QUOTE_CHARS else text[: QUOTE_CHARS - 1] + "…"
        return escape(clipped)
    start, end = span
    lead = text[:start]
    if len(lead) > 80:
        lead = "…" + lead[-79:]
    tail = text[end:]
    if len(tail) > 80:
        tail = tail[:79] + "…"
    return f"{escape(lead)}<mark>{escape(text[start:end])}</mark>{escape(tail)}"


def _examples(r: ReportInputs, rule: str) -> str:
    picked: list[tuple[Verdict, Finding]] = []
    for wanted in (Outcome.VIOLATION, Outcome.UNCERTAIN):
        for verdict in r.verdicts:
            if len(picked) >= EXAMPLES:
                break
            finding = next(
                (f for f in verdict.findings if f.rule == rule and f.outcome is wanted), None
            )
            if finding is not None and all(v.call_id != verdict.call_id for v, _ in picked):
                picked.append((verdict, finding))
    if not picked:
        return ""
    items = []
    for verdict, finding in picked:
        call = r.calls.get(verdict.call_id)
        turn = None
        if call is not None and finding.turn_idx is not None:
            turn = next((t for t in call.turns if t.idx == finding.turn_idx), None)
        where = "whole call" if finding.turn_idx is None else f"turn {finding.turn_idx}"
        quote = (
            f"<blockquote>{_quote(turn.text, finding.span)}</blockquote>"
            if turn is not None
            else ""
        )
        href = route(
            "calls",
            call=verdict.call_id,
            turn=None if finding.turn_idx is None else str(finding.turn_idx),
        )
        outcome = "Violation" if finding.outcome is Outcome.VIOLATION else "Needs review"
        items.append(
            f'<li><a class="example" href="{href}"><span class="ex-head">'
            f'<span class="mono">{escape(verdict.call_id)}</span> · {escape(where)} · '
            f'{outcome}</span><span class="ex-msg">{escape(finding.message)}</span>{quote}</a></li>'
        )
    return f'<h4 class="minor-head">Example evidence</h4><ul class="examples">{"".join(items)}</ul>'
