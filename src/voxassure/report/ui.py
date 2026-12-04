"""Small HTML building blocks shared by the report pages. Every value is escaped here or
by the caller; numbers are formatted the same way everywhere."""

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


def route(page: str, **params: str | None) -> str:
    """An in-page route, e.g. #calls?rule=R3&version=2026.11.4 (escaped for an attribute)."""
    query = urlencode(sorted((k, v) for k, v in params.items() if v))
    return escape(f"#{page}?{query}" if query else f"#{page}")


def link(page: str, text: str, cls: str = "go", **params: str | None) -> str:
    return f'<a class="{cls}" href="{route(page, **params)}">{escape(text)}</a>'


def head(title: str, lede: str = "", level: int = 2, extra: str = "") -> str:
    lede_html = f'<p class="lede">{lede}</p>' if lede else ""
    return f'<div class="sec-head"><h{level}>{escape(title)}</h{level}>{extra}{lede_html}</div>'


def more(summary: str, body: str, cls: str = "") -> str:
    """Progressive disclosure: a native, keyboard-accessible expander."""
    return (
        f'<details class="more {cls}"><summary><span class="chev" aria-hidden="true"></span>'
        f'{escape(summary)}</summary><div class="more-body">{body}</div></details>'
    )


def table(headers: list[str], rows: list[list[str]], numeric: set[int] | None = None) -> str:
    """A data table from already-escaped cell HTML."""
    numeric = numeric or set()

    def cell(tag: str, index: int, content: str) -> str:
        cls = ' class="num"' if index in numeric else ""
        return f"<{tag}{cls}>{content}</{tag}>"

    head_row = "".join(cell("th", i, h) for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(cell("td", i, c) for i, c in enumerate(row)) + "</tr>" for row in rows
    )
    return (
        f'<div class="table-wrap"><table class="data"><thead><tr>{head_row}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def empty(title: str, text: str) -> str:
    return f'<div class="empty"><p class="empty-title">{escape(title)}</p><p>{text}</p></div>'
