"""Small HTML building blocks shared by the report pages. Every value is escaped here or
by the caller; numbers are formatted the same way everywhere.

Every page has the same anatomy: a page header, a strip of key figures, then panels that
hold tables or charts. Methodology sits behind an "about" disclosure, one click away.
"""

from __future__ import annotations

from datetime import date
from html import escape
from urllib.parse import urlencode


def num(value: int) -> str:
    return f"{value:,}"


def pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "–"
    return f"{value * 100:.{digits}f}%"


def share(part: int, whole: int) -> str:
    return pct(part / whole) if whole else "–"


def ci(interval: object) -> str:
    if not isinstance(interval, (list, tuple)) or len(interval) != 2:
        return ""
    return f"{interval[0] * 100:.1f}–{interval[1] * 100:.1f}%"


def day_label(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%a %d %b")
    except ValueError:
        return iso


def period(first: str | None, last: str | None) -> str:
    if not first or not last:
        return "dates unknown"
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    if a == b:
        return a.strftime("%d %b %Y")
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{b.strftime('%d %b %Y')}"
    return f"{a.strftime('%d %b')} – {b.strftime('%d %b %Y')}"


def dot(kind: str, label: str = "") -> str:
    """A status or severity dot: ok, warn, bad, neutral, critical, major, minor."""
    hidden = ' aria-hidden="true"' if not label else f' role="img" aria-label="{escape(label)}"'
    return f'<span class="dot {escape(kind)}"{hidden}></span>'


def chip(kind: str, label: str) -> str:
    """A dot and its word, e.g. a severity or a check status."""
    return f'<span class="chip {escape(kind)}">{dot(kind)}{escape(label)}</span>'


VERDICT_BADGE = {"FAIL": ("bad", "Failed"), "ESCALATE": ("warn", "Needs review"),
                 "PASS": ("ok", "Passed")}  # fmt: skip


def badge(kind: str, label: str) -> str:
    """A filled status label, used for verdicts and overall states."""
    return f'<span class="badge {escape(kind)}">{escape(label)}</span>'


def route(page: str, **params: str | None) -> str:
    """An in-page route, e.g. #calls?rule=R3&version=2026.11.4 (escaped for an attribute)."""
    query = urlencode(sorted((k, v) for k, v in params.items() if v))
    return escape(f"#{page}?{query}" if query else f"#{page}")


def link(page: str, text: str, cls: str = "go", **params: str | None) -> str:
    return f'<a class="{cls}" href="{route(page, **params)}">{escape(text)}</a>'


def page_head(page: str, title: str, desc: str, crumb: str, aside: str = "") -> str:
    """The header every page opens with: where you are, what this page answers."""
    aside_html = f'<div class="ph-aside">{aside}</div>' if aside else ""
    return (
        f'<header class="page-head"><div class="ph-text"><p class="crumb">{escape(crumb)}</p>'
        f'<h1 id="{page}-title">{escape(title)}</h1><p class="ph-desc">{desc}</p></div>'
        f"{aside_html}</header>"
    )


def kpi(
    label: str, value: str, sub: str = "", href: str = "", tone: str = "", tag: str = ""
) -> str:
    """One key figure. With `href` the whole cell is a link to the matching view; `tag` is
    a small marker beside the value (e.g. where the number was measured)."""
    marker = dot(tone) if tone else ""
    inner = (
        f'<span class="kpi-label">{marker}{escape(label)}</span>'
        f'<span class="kpi-value">{escape(value)}{tag}</span>'
        + (f'<span class="kpi-sub">{sub}</span>' if sub else "")
    )
    if href:
        return f'<a class="kpi link" href="{href}">{inner}</a>'
    return f'<div class="kpi">{inner}</div>'


def kpis(cells: list[str], label: str, columns: int | None = None) -> str:
    """A strip of key figures; `columns` when a cell spans more than one column."""
    return (
        f'<div class="kpis" role="group" aria-label="{escape(label)}" '
        f'style="--n:{columns or len(cells)}">{"".join(cells)}</div>'
    )


def panel(
    title: str,
    body: str,
    *,
    pid: str = "",
    sub: str = "",
    actions: str = "",
    foot: str = "",
    flush: bool = False,
    cls: str = "",
    tag: str = "",
) -> str:
    """A titled region. `flush` drops the body padding for tables that run edge to edge;
    `tag` is trusted HTML (a source tag) placed after the escaped title."""
    heading_id = f' id="{pid}"' if pid else ""
    labelled = f' aria-labelledby="{pid}"' if pid else ""
    sub_html = f'<p class="panel-sub">{sub}</p>' if sub else ""
    actions_html = f'<div class="panel-actions">{actions}</div>' if actions else ""
    foot_html = f'<div class="panel-foot">{foot}</div>' if foot else ""
    body_cls = "panel-body flush" if flush else "panel-body"
    return (
        f'<section class="panel {cls}"{labelled}><div class="panel-head"><div>'
        f'<h2 class="panel-title"{heading_id}>{escape(title)}{tag}</h2>{sub_html}</div>'
        f'{actions_html}</div><div class="{body_cls}">{body}</div>{foot_html}</section>'
    )


def about(summary: str, body: str) -> str:
    """Methodology on demand: a native, keyboard-accessible disclosure."""
    return (
        f'<details class="about"><summary><span class="i" aria-hidden="true">i</span>'
        f'{escape(summary)}</summary><div class="about-body">{body}</div></details>'
    )


def more(summary: str, body: str, cls: str = "") -> str:
    """Progressive disclosure for supporting values (the numbers behind a chart)."""
    return (
        f'<details class="more {cls}"><summary><span class="chev" aria-hidden="true"></span>'
        f'{escape(summary)}</summary><div class="more-body">{body}</div></details>'
    )


def tabs(group: str, items: list[tuple[str, str, str]]) -> str:
    """Page-level tabs: (key, label HTML, panel HTML). The script shows one panel at a time
    and keeps the choice in the URL (#page?tab=key); without it every panel is shown."""
    bar = "".join(
        f'<button type="button" role="tab" class="tab" id="tab-{group}-{key}" '
        f'aria-controls="tp-{group}-{key}" aria-selected="{"true" if index == 0 else "false"}" '
        f'data-tab="{key}">{label}</button>'
        for index, (key, label, _) in enumerate(items)
    )
    panels = "".join(
        f'<div class="tab-panel" role="tabpanel" id="tp-{group}-{key}" data-tab="{key}" '
        f'aria-labelledby="tab-{group}-{key}">{body}</div>'
        for key, _, body in items
    )
    return (
        f'<div class="tabset" data-tabs="{group}"><div class="tabs" role="tablist">{bar}</div>'
        f"{panels}</div>"
    )


def table(
    headers: list[str],
    rows: list[list[str]],
    numeric: set[int] | None = None,
    cls: str = "",
) -> str:
    """A data table from already-escaped cell HTML."""
    numeric = numeric or set()

    def cell(tag: str, index: int, content: str) -> str:
        css = ' class="num"' if index in numeric else ""
        return f"<{tag}{css}>{content}</{tag}>"

    head_row = "".join(cell("th", i, h) for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(cell("td", i, c) for i, c in enumerate(row)) + "</tr>" for row in rows
    )
    return (
        f'<div class="table-wrap"><table class="data {cls}"><thead><tr>{head_row}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def empty(title: str, text: str) -> str:
    return f'<div class="empty"><p class="empty-title">{escape(title)}</p><p>{text}</p></div>'


VALIDATED_TIP = "Measured when this exact policy was validated on labelled calls, not on this batch"


def validated_tag(on: bool = True) -> str:
    """Marks a number that comes from the policy's validation run, not this batch."""
    if not on:
        return ""
    return (
        f'<span class="sr">, </span><span class="src-tag" title="{VALIDATED_TIP}">Validated</span>'
    )


def bar(value: float, kind: str = "accent", low: float | None = None) -> str:
    """A thin horizontal meter (0..1), with an optional tick at a lower bound."""
    tick = (
        f'<b style="left:{low * 100:.1f}%" title="95% lower bound"></b>' if low is not None else ""
    )
    return (
        f'<span class="meter {escape(kind)}" aria-hidden="true">'
        f'<i style="width:{max(0.0, min(1.0, value)) * 100:.1f}%"></i>{tick}</span>'
    )
