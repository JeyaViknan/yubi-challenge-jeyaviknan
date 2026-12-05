"""The Rules page: every rule with its impact and detection quality, details on demand.

A sortable table answers "which rules are broken, how often, and can I trust the
detector" (coverage = caught by FAIL or review, precision = FAIL precision, switchable by
data split). Selecting a rule opens an inspector beside the table with the regulation it
cites, calibration for language-model rules, statistics per data split (recall, F1,
Wilson intervals, confusion counts) and example evidence linking to the turn.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.policy.dsl import FuzzyRule
from voxassure.report.facts import (
    LAYER_NAMES,
    SEVERITY_RANK,
    SPLIT_LABELS,
    RuleActivity,
    audit_crumb,
    quality,
    rule_activity,
)
from voxassure.report.sources import rules_source_note
from voxassure.report.ui import (
    about,
    bar,
    chip,
    ci,
    empty,
    kpi,
    kpis,
    link,
    num,
    page_head,
    pct,
    route,
    share,
    validated_tag,
)
from voxassure.schema import Finding, Outcome, Verdict

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

SPLITS = ("all", "dev", "heldout", "redteam")
SHORT = {"all": "All", "dev": "Familiar", "heldout": "Unseen", "redteam": "Attacks"}
EXAMPLES = 4
QUOTE_CHARS = 220


def _scores(r: ReportInputs) -> dict[str, Any]:
    """Per-rule labelled scores: this batch's, or the policy's validation run's."""
    q = quality(r)
    return q.rules if q is not None else {}


def _splits(r: ReportInputs) -> list[str]:
    present = {split for scores in _scores(r).values() for split in scores}
    return [split for split in SPLITS if split in present]


def _coverage(part: dict[str, Any] | None) -> float | None:
    either = part["fail_or_escalate"] if part else None
    if either is None or either["tp"] + either["fn"] == 0:
        return None
    return float(either["recall"])


def _precision(part: dict[str, Any] | None) -> float | None:
    fail = part["fail"] if part else None
    if fail is None or fail["precision"] is None:
        return None
    return float(fail["precision"])


def _level(value: float) -> str:
    return "ok" if value >= 0.95 else "warn" if value >= 0.8 else "bad"


def _metric_cells(r: ReportInputs, rule: str) -> tuple[str, str]:
    splits = _splits(r)
    if not splits:
        na = '<span class="na" title="needs labelled calls">–</span>'
        return na, na
    scores = _scores(r).get(rule, {})
    coverage, precision = [], []
    for split in splits:
        part = scores.get(split)
        cov, prec = _coverage(part), _precision(part)
        cov_html = (
            '<span class="na" title="no planted violations here">–</span>'
            if cov is None
            else f'{bar(cov, _level(cov))}<span class="meter-n">{pct(cov)}</span>'
        )
        prec_html = (
            '<span class="na" title="nothing failed here">–</span>' if prec is None else pct(prec)
        )
        coverage.append(
            f'<span class="by-split" data-split="{split}" data-v="{-1 if cov is None else cov}">'
            f"{cov_html}</span>"
        )
        precision.append(
            f'<span class="by-split" data-split="{split}" '
            f'data-v="{-1 if prec is None else prec}">{prec_html}</span>'
        )
    return "".join(coverage), "".join(precision)


def _profile(r: ReportInputs, rule: str) -> str:
    """Coverage on each data split as dots on one 0-100% track, one lane per split, so the
    drop from familiar to unseen phrasing and attacks reads at a glance, rule against rule."""
    scores = _scores(r).get(rule, {})
    dots, said = [], []
    for lane, split in enumerate(("dev", "heldout", "redteam")):
        cov = _coverage(scores.get(split))
        if cov is None:
            continue
        name = SPLIT_LABELS[split][0]
        dots.append(
            f'<i class="sd sd-{split}" style="left:{cov * 100:.1f}%;top:{1 + lane * 6}px" '
            f'title="{escape(name)}: {pct(cov)}"></i>'
        )
        said.append(f"{name.lower()} {pct(cov)}")
    if not dots:
        return '<span class="na" title="needs labelled calls">–</span>'
    return (
        f'<span class="strip" role="img" aria-label="Coverage: {escape(", ".join(said))}">'
        f'<b class="strip-80"></b><b class="strip-95"></b>{"".join(dots)}</span>'
    )


def _figures(r: ReportInputs, activity: dict[str, RuleActivity]) -> str:
    in_pack = {compiled.spec.id for compiled in r.policy.rules}
    pack_items = [a for a in activity.values() if a.info.id in in_pack]
    checks = len(activity) - len(pack_items)
    broken = [a for a in pack_items if a.violating]
    critical = [a for a in broken if a.info.severity == "critical"]
    input_checks = f"+ {checks} input check{'s' * (checks != 1)}" if checks else "no input checks"
    cells = [
        kpi("Rules in pack", num(len(pack_items)), input_checks),
        kpi(
            "Rules broken",
            num(len(broken)),
            f"of {len(pack_items)} in this audit",
            tone="bad" if broken else "ok",
        ),
        kpi(
            "Critical rules broken",
            num(len(critical)),
            ", ".join(a.info.id for a in critical[:6]) or "none",
            tone="bad" if critical else "ok",
        ),
    ]
    scores = _scores(r)
    q = quality(r)
    validated = q is not None and q.validated
    where = "validation run" if validated else "all labelled calls"
    coverage, precision = [], []
    for rule in sorted(in_pack):
        overall = scores.get(rule, {}).get("all")
        if (value := _coverage(overall)) is not None:
            coverage.append((value, rule))
        if (value := _precision(overall)) is not None:
            precision.append((value, rule))
    for label, values in (("Lowest coverage", coverage), ("Lowest precision", precision)):
        if values:
            low, rule = min(values)
            cells.append(
                kpi(
                    label,
                    pct(low),
                    f"{escape(rule)} · {where}",
                    route("rules", rule=rule),
                    _level(low),
                    validated_tag(validated),
                )
            )
    if not coverage and not precision:
        cells.append(kpi("Detection quality", "–", "needs labelled calls"))
    return kpis(cells, "Rule figures")


def _toolbar(splits: list[str]) -> str:
    parts = [
        '<div class="toolbar" role="group" aria-label="Rule filters">'
        '<label class="search"><span class="sr">Search rules</span>'
        '<input id="rule-search" type="search" autocomplete="off" spellcheck="false" '
        'placeholder="Filter by id or name"></label>'
    ]
    if splits:
        buttons = "".join(
            f'<button type="button" data-split="{s}" '
            f'aria-pressed="{"true" if s == "all" else "false"}">{SHORT[s]}</button>'
            for s in splits
        )
        parts.append(
            f'<div class="seg" id="rule-split" role="group" aria-label="Data split">{buttons}</div>'
        )
    parts.append(
        '<label><span class="sr">Severity</span><select id="rule-severity">'
        '<option value="">Any severity</option><option value="critical">Critical</option>'
        '<option value="major">Major</option><option value="minor">Minor</option></select></label>'
        '<label><span class="sr">Detection layer</span><select id="rule-layer">'
        '<option value="">Any layer</option>'
        + "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in LAYER_NAMES.items())
        + "</select></label>"
        '<label class="toggle"><input type="checkbox" id="rule-active"> With violations</label>'
        '<span class="toolbar-count" id="rule-count" aria-live="polite"></span></div>'
    )
    return "".join(parts)


def rules_page(r: ReportInputs) -> str:
    activity = rule_activity(r)
    splits = _splits(r)
    pack = r.statement["policy"]
    total = r.statement["calls_audited"]
    most = max([a.violating for a in activity.values()] + [1])
    rows = "".join(
        _rule_row(r, item, total, most, order) for order, item in enumerate(activity.values())
    )
    details = "".join(_detail(r, item, total) for item in activity.values())
    q = quality(r)
    validated = q is not None and q.validated
    unevaluated = q.unevaluated if q is not None else []
    note = (
        f'<p class="note warn-text">Labelled but not in this pack, so not evaluated: '
        f"{escape(', '.join(unevaluated))}.</p>"
        if unevaluated
        else ""
    )
    method = about(
        "How coverage and precision are measured",
        "<p><strong>Coverage</strong> is the share of planted violations Argus caught, by "
        "failing the call or sending it for review. <strong>Precision</strong> is the share of "
        "failures that were real. Both are per (call, rule) on labelled calls where the rule "
        "applies, and switch with the data split above: familiar phrasing (families used to "
        "build the rules), unseen phrasing (held-out families) and attacks (red-team families "
        "written to evade detection). The <em>By split</em> column puts all three side by "
        "side on one 0 to 100% track (solid: familiar, light: unseen, ring: attacks; faint "
        "lines at 80% and 95%). Open a rule for Wilson 95% intervals and confusion counts.</p>"
        + (
            "<p>This batch has no labels, so both come from the validation run of this exact "
            "policy (same pack, cue words and trained classifier); a changed policy hides them."
            "</p>"
            if validated
            else ""
        )
        if splits
        else "<p>Coverage and precision need labelled calls. This batch has none and there "
        "is no validation profile for this policy (<code>voxassure validate</code>).</p>",
    )
    sortable = (
        ("rule", "Rule", ""),
        ("severity", "Severity", ""),
        ("calls", "Calls affected", "num"),
        ("review", "To review", "num hide-sm"),
        ("coverage", "Coverage", ""),
        ("precision", "Precision", "num hide-sm"),
    )
    tagged = {"coverage", "precision"} if validated else set()
    head = "".join(
        f'<th class="{cls}" aria-sort="none"><button type="button" class="sort" '
        f'data-sort="{key}">{label}</button>{validated_tag(key in tagged)}</th>'
        + (_profile_head() if key == "coverage" else "")
        for key, label, cls in sortable
    )
    return (
        '<section class="page page-rules" data-page="rules" aria-labelledby="rules-title">'
        + page_head(
            "rules",
            "Rules",
            f"The rules of pack {escape(pack['pack'])} {escape(pack['version'])} and Argus's own "
            "input checks: how often each was broken and how far its detector can be trusted. "
            "Select a rule for its regulation, statistics and evidence.",
            f"Audit · {audit_crumb(r)}",
        )
        + _figures(r, activity)
        + _toolbar(splits)
        + rules_source_note(r)
        + '<div class="split-view" id="rule-view"><div class="panel table-panel">'
        '<div class="table-wrap"><table class="data rules-table" id="rule-table">'
        f'<thead><tr>{head}<th class="chev-cell"><span class="sr">Open</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
        + empty("No rules match", "Change the search, severity or layer filter.").replace(
            'class="empty"', 'class="empty" id="rules-empty" hidden', 1
        )
        + f'<div class="panel-foot">{method}{note}</div></div>'
        '<aside class="inspector" id="rule-panel" aria-label="Rule details" hidden>'
        '<button type="button" class="icon-btn close" id="rule-close" aria-label="Close details">'
        "</button>"
        f"{details}</aside></div></section>"
    )


def _profile_head() -> str:
    keys = "".join(
        f'<i class="sd sd-{split}" title="{escape(SPLIT_LABELS[split][0])}"></i>'
        for split in ("dev", "heldout", "redteam")
    )
    return (
        '<th class="hide-sm profile-cell" title="Coverage on familiar phrasing, unseen phrasing '
        f'and attacks, 0 to 100%; faint lines at 80% and 95%">By split <span class="sd-keys" '
        f'aria-hidden="true">{keys}</span></th>'
    )


def _rule_row(r: ReportInputs, item: RuleActivity, total: int, most: int, order: int) -> str:
    info = item.info
    coverage, precision = _metric_cells(r, info.id)
    affected = (
        f'<span class="cell-n">{num(item.violating)}</span>'
        f'<span class="cell-sub">{share(item.violating, total)}</span>'
        if item.violating
        else '<span class="cell-n muted">0</span>'
    )
    active = 1 if item.violating or item.uncertain else 0
    return (
        f'<tr class="rule-row" tabindex="0" data-rule="{escape(info.id)}" data-order="{order}" '
        f'data-title="{escape(info.title.lower())}" data-severity="{escape(info.severity)}" '
        f'data-sev="{SEVERITY_RANK.get(info.severity, 3)}" data-layer="{escape(info.layer)}" '
        f'data-calls="{item.violating}" data-review="{item.uncertain}" data-active="{active}">'
        f'<td><span class="t-strong">{escape(info.title)}</span>'
        f'<span class="t-sub"><span class="mono">{escape(info.id)}</span> · '
        f"{escape(LAYER_NAMES[info.layer])}</span></td>"
        f"<td>{chip(info.severity, info.severity.capitalize())}</td>"
        f'<td class="num"><span class="calls-cell">{bar(item.violating / most, "bad")}'
        f'<span class="cell-stack">{affected}</span></span></td>'
        f'<td class="num hide-sm">{num(item.uncertain) if item.uncertain else "–"}</td>'
        f'<td class="cov-cell">{coverage}</td>'
        f'<td class="hide-sm profile-cell">{_profile(r, info.id)}</td>'
        f'<td class="num hide-sm prec-cell">{precision}</td>'
        '<td class="chev-cell"><span class="chev" aria-hidden="true"></span></td></tr>'
    )


def _detail(r: ReportInputs, item: RuleActivity, total: int) -> str:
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
    fact_html = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in facts)
    stats = (
        '<div class="insp-stats">'
        f'<div><span class="kpi-label">Calls affected</span><span class="insp-n">'
        f'{num(item.violating)}</span><span class="kpi-sub">{share(item.violating, total)}'
        "</span></div>"
        f'<div><span class="kpi-label">To review</span><span class="insp-n">'
        f'{num(item.uncertain)}</span><span class="kpi-sub">uncertain only</span></div>'
        f'<div><span class="kpi-label">Evaluated on</span><span class="insp-n">'
        f'{num(item.evaluated)}</span><span class="kpi-sub">calls</span></div></div>'
    )
    action = (
        f'<a class="btn primary" href="{route("calls", rule=info.id)}">'
        f"Open {num(item.violating + item.uncertain)} calls with this rule</a>"
        if item.violating or item.uncertain
        else ""
    )
    return (
        f'<div class="rule-detail" data-rule="{escape(info.id)}" hidden>'
        f'<div class="insp-head"><p class="insp-kicker"><span class="mono">{escape(info.id)}'
        f"</span> · {escape(LAYER_NAMES[info.layer])}</p><h2>{escape(info.title)}</h2>"
        f"{chip(info.severity, info.severity.capitalize())}</div>"
        f"{stats}"
        f'<div class="insp-sec"><h3>About the rule</h3><dl class="facts">{fact_html}</dl></div>'
        f"{_stats(r, info.id)}{_examples(r, info.id)}"
        f"{f'<div class="insp-foot">{action}</div>' if action else ''}</div>"
    )


def _counts(part: dict[str, Any]) -> str:
    return f'<span class="mono">{part["tp"]}/{part["fp"]}/<wbr>{part["fn"]}/{part["tn"]}</span>'


def _stats(r: ReportInputs, rule: str) -> str:
    q = quality(r)
    if q is None or rule not in q.rules:
        return ""
    scores = q.rules[rule]
    present = [split for split in SPLITS if split in scores]
    parts = {split: scores[split] for split in present}

    def row(label: str, cell: Any) -> str:
        cells = "".join(f'<td class="num">{cell(parts[split])}</td>' for split in present)
        return f'<tr><th scope="row">{label}</th>{cells}</tr>'

    def with_ci(value: float | None, interval: object) -> str:
        bound = ci(interval)
        return pct(value) + (f'<span class="ci">{bound}</span>' if bound else "")

    rows = [
        row("Planted violations", lambda p: num(p["fail"]["tp"] + p["fail"]["fn"])),
        row(
            "Caught (fail or review)",
            lambda p: with_ci(
                p["fail_or_escalate"]["recall"], p["fail_or_escalate"]["recall_ci95"]
            ),
        ),
        row("Fail recall", lambda p: pct(p["fail"]["recall"])),
        row(
            "Fail precision", lambda p: with_ci(p["fail"]["precision"], p["fail"]["precision_ci95"])
        ),
        row("F1", lambda p: pct(p["fail"]["f1"])),
        row("Right turn", lambda p: pct(p.get("turn_localisation"))),
        row("Fail TP/FP/FN/TN", lambda p: _counts(p["fail"])),
        row("Fail or review TP/FP/FN/TN", lambda p: _counts(p["fail_or_escalate"])),
    ]
    head = "".join(
        f'<th class="num" title="{escape(SPLIT_LABELS[s][1])}">{SHORT[s]}</th>' for s in present
    )
    return (
        f'<div class="insp-sec"><h3>Detection statistics{validated_tag(q.validated)}</h3>'
        '<div class="table-wrap"><table class="data compact stats-table">'
        f"<thead><tr><th>Measure</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody>"
        "</table></div>"
        + about(
            "What these numbers mean",
            "<p>Per (call, rule) on labelled calls where the rule applies. Ranges are Wilson "
            "95% intervals. Right turn: share of caught violations pinned to the labelled turn. "
            "Familiar = development families A-F, Unseen = held-out families G-J, Attacks = "
            "red-team families.</p>"
            + (
                f"<p>From the validation run of this exact policy ({num(q.calls)} labelled "
                "calls); this batch has no labels.</p>"
                if q.validated
                else ""
            ),
        )
        + "</div>"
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
        outcome = (
            chip("bad", "Violation")
            if finding.outcome is Outcome.VIOLATION
            else chip("warn", "Needs review")
        )
        items.append(
            f'<li><a class="example" href="{href}"><span class="ex-head">'
            f'<span class="mono">{escape(verdict.call_id)}</span><span>{escape(where)}</span>'
            f'{outcome}</span><span class="ex-msg">{escape(finding.message)}</span>{quote}</a></li>'
        )
    more = link("calls", "All calls with this rule", rule=rule)
    return (
        '<div class="insp-sec"><h3>Example evidence</h3>'
        f'<ul class="examples">{"".join(items)}</ul><p class="sec-foot">{more}</p></div>'
    )
