"""Where the detection numbers come from, shown next to them.

Two kinds of evidence back the catch rates. Recall is measured on labelled calls: this
batch's own labels, or (a batch without labels) the validation run of this exact policy.
Planted test calls (canaries) are checked live on every batch, labels or not. The panel
puts the two side by side so a reader sees at a glance what was measured where.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from voxassure.assurance.validation import INVALID, STALE
from voxassure.report.facts import LAYER_NAMES, SPLIT_LABELS, Quality, quality, rule_info
from voxassure.report.ui import about, num, panel, route, validated_tag

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

SPLIT_ORDER = ("dev", "heldout", "redteam")


def source_panel(r: ReportInputs) -> str:
    q = quality(r)
    return panel(
        "Where these numbers come from",
        f'<div class="sources">{_recall_source(r, q)}{_live_source(r)}</div>',
        pid="sources-title",
        foot=about(
            "Why two kinds of evidence",
            "<p>Recall needs to know which calls really broke a rule, so it is measured on "
            "labelled calls. When the batch has none, Argus shows the recall this exact policy "
            "(same rules, cue words and trained classifier: one hash) reached on its validation "
            "run, and marks every such number <em>Validated</em>. A changed policy changes the "
            "hash and hides them. Planted test calls need no labels: they are known to break "
            "one rule each, are mixed blind into every batch and are removed before anything "
            "is counted, so they show whether the detectors still work on this very run.</p>",
        ),
    )


def _composition(q: Quality) -> str:
    counts = [(split, q.calls_by_split.get(split, 0)) for split in SPLIT_ORDER]
    counts = [(split, n) for split, n in counts if n]
    if not counts:
        return ""
    segs = "".join(
        f'<span class="cmp-{split}" style="flex-grow:{n}" '
        f'title="{escape(SPLIT_LABELS[split][0])}: {num(n)} calls"></span>'
        for split, n in counts
    )
    keys = "".join(
        f'<span class="key"><i class="cmp-{split}"></i>{escape(SPLIT_LABELS[split][0])} '
        f'<span class="num">{num(n)}</span></span>'
        for split, n in counts
    )
    label = ", ".join(f"{num(n)} {SPLIT_LABELS[split][0].lower()}" for split, n in counts)
    return (
        f'<div class="cmp" role="img" aria-label="Labelled calls: {label}">{segs}</div>'
        f'<div class="cmp-keys">{keys}</div>'
    )


def _recall_source(r: ReportInputs, q: Quality | None) -> str:
    if q is not None and not q.validated:
        return (
            '<div class="source"><p class="source-kicker">Recall measured on</p>'
            '<p class="source-title">This batch\'s labels</p>'
            f'<p class="source-sub">{num(q.calls)} labelled calls in this batch</p>'
            f"{_composition(q)}</div>"
        )
    if q is not None:
        check = r.validation
        found = (check.found_hash or "") if check is not None else ""
        source = check.profile["data"]["source"] if check and check.profile else ""
        return (
            '<div class="source"><p class="source-kicker">Recall measured on</p>'
            f'<p class="source-title">The policy\'s validation run {validated_tag()}</p>'
            f'<p class="source-sub">{num(q.calls)} labelled calls ({escape(source)}) under '
            f'this exact policy, <span class="mono">{escape(found[7:19])}</span>. This batch '
            "has no labels.</p>"
            f"{_composition(q)}</div>"
        )
    check = r.validation
    if check is not None and check.status == STALE:
        text = (
            "This batch has no labels, and the validation profile was measured under another "
            f'policy (<span class="mono">{escape((check.found_hash or "")[7:19])}</span>), so '
            "its numbers are not shown. Run <code>voxassure validate</code> on labelled calls "
            "to refresh it."
        )
        kind = "warn"
    elif check is not None and check.status == INVALID:
        text = f"This batch has no labels, and {escape(check.path)} is not a validation profile."
        kind = "warn"
    else:
        text = (
            "This batch has no labels and this policy has no validation profile, so recall "
            "is not measured. Run <code>voxassure validate</code> on labelled calls."
        )
        kind = "neutral"
    return (
        f'<div class="source {kind}"><p class="source-kicker">Recall measured on</p>'
        f'<p class="source-title">Not measured</p><p class="source-sub">{text}</p></div>'
    )


def _live_source(r: ReportInputs) -> str:
    canaries = r.canaries
    head = (
        '<p class="source-kicker">Checked live on this batch</p>'
        '<p class="source-title">Planted test calls</p>'
    )
    if canaries is None:
        return (
            f'<div class="source neutral">{head}<p class="source-sub">None were planted '
            "(--no-canaries), so nothing shows the detectors still work on this run.</p></div>"
        )
    groups: dict[str, list[str]] = {"decides": [], "fuzzy": []}
    for row in canaries["rows"]:
        info = rule_info(r.policy, row["rule"])
        kind = "ok" if row["caught"] else "bad"
        result = "caught" if row["caught"] else "missed"
        tile = (
            f'<li class="tile {kind}" title="{escape(info.id)} · {escape(info.title)} · '
            f'{escape(LAYER_NAMES[info.layer])}: {result}"><span class="mono">{escape(info.id)}'
            f'</span><span class="sr"> {result}</span></li>'
        )
        groups["fuzzy" if info.layer == "fuzzy" else "decides"].append(tile)
    exact = f"{canaries['deterministic_caught']}/{canaries['deterministic_planted']}"
    fuzzy_n = canaries["planted"] - canaries["deterministic_planted"]
    fuzzy_caught = canaries["caught"] - canaries["deterministic_caught"]
    parts = []
    if groups["decides"]:
        parts.append(
            f'<p class="tile-label">Deterministic rules · {exact} caught · these decide health</p>'
            f'<ul class="tiles">{"".join(groups["decides"])}</ul>'
        )
    if groups["fuzzy"]:
        parts.append(
            f'<p class="tile-label">Language-model rules · {fuzzy_caught}/{fuzzy_n} caught · '
            "a miss is within their designed rate</p>"
            f'<ul class="tiles">{"".join(groups["fuzzy"])}</ul>'
        )
    link = f'<a class="go" href="{route("integrity", tab="checks")}">Self-checks</a>'
    return (
        f'<div class="source">{head}<p class="source-sub">{canaries["caught"]} of '
        f"{canaries['planted']} caught. Each call breaks one rule on purpose.</p>"
        f'{"".join(parts)}<p class="source-foot">{link}</p></div>'
    )


def rules_source_note(r: ReportInputs) -> str:
    """One line above the rules table saying where coverage and precision come from."""
    q = quality(r)
    if q is None or not q.validated:
        return ""
    return (
        f'<p class="src-note">{validated_tag()} Coverage and precision come from the validation '
        f"run of this exact policy ({num(q.calls)} labelled calls); this batch has no labels. "
        f'<a class="go" href="{route("detection")}">Sources</a></p>'
    )
