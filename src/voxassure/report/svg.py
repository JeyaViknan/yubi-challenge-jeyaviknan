"""A small inline-SVG line chart: axes, grid, series, labelled points and guide lines.

Enough for the report's three charts (cost-recall, reliability, CUSUM) without a plotting
library or any external asset. Colours come from CSS classes in report/static.py.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from html import escape

WIDTH = 560
HEIGHT = 330
LEFT, RIGHT, TOP, BOTTOM = 62, 18, 16, 52


@dataclass(frozen=True)
class Series:
    name: str
    points: Sequence[tuple[float, float]]
    css: str  # line/point colour class
    labels: Sequence[str] = ()  # one per point, drawn next to it; "" for none
    line: bool = True
    dots: bool = True


@dataclass(frozen=True)
class Marker:
    x: float
    y: float
    label: str
    css: str


@dataclass(frozen=True)
class Guide:
    value: float
    label: str
    horizontal: bool = True


@dataclass(frozen=True)
class Axes:
    x_range: tuple[float, float]
    y_range: tuple[float, float]
    x_ticks: Sequence[float]
    y_ticks: Sequence[float]
    x_label: str
    y_label: str
    x_format: Callable[[float], str] = field(default=lambda v: f"{v:g}")
    y_format: Callable[[float], str] = field(default=lambda v: f"{v:g}")


def _scale(value: float, low: float, high: float, start: float, end: float) -> float:
    if high == low:
        return start
    return start + (value - low) / (high - low) * (end - start)


def line_chart(
    title: str,
    axes: Axes,
    series: Sequence[Series],
    markers: Sequence[Marker] = (),
    guides: Sequence[Guide] = (),
) -> str:
    x0, x1 = LEFT, WIDTH - RIGHT
    y0, y1 = HEIGHT - BOTTOM, TOP

    def px(x: float) -> float:
        return round(_scale(x, *axes.x_range, x0, x1), 1)

    def py(y: float) -> float:
        return round(_scale(y, *axes.y_range, y0, y1), 1)

    out = [
        f'<svg class="chart" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{escape(title)}"><title>{escape(title)}</title>'
    ]
    for tick in axes.y_ticks:
        y = py(tick)
        out.append(f'<line class="grid" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}"/>')
        out.append(
            f'<text class="tick" x="{x0 - 6}" y="{y + 4}" text-anchor="end">'
            f"{escape(axes.y_format(tick))}</text>"
        )
    for tick in axes.x_ticks:
        x = px(tick)
        out.append(f'<line class="grid" x1="{x}" y1="{y0}" x2="{x}" y2="{y1}"/>')
        out.append(
            f'<text class="tick" x="{x}" y="{y0 + 16}" text-anchor="middle">'
            f"{escape(axes.x_format(tick))}</text>"
        )
    out.append(f'<line class="axis" x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}"/>')
    out.append(f'<line class="axis" x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}"/>')
    out.append(
        f'<text class="label" x="{(x0 + x1) / 2}" y="{HEIGHT - 12}" text-anchor="middle">'
        f"{escape(axes.x_label)}</text>"
    )
    out.append(
        f'<text class="label" x="14" y="{(y0 + y1) / 2}" text-anchor="middle" '
        f'transform="rotate(-90 14 {(y0 + y1) / 2})">{escape(axes.y_label)}</text>'
    )
    for guide in guides:
        if guide.horizontal:
            y = py(guide.value)
            out.append(f'<line class="guide" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}"/>')
            out.append(
                f'<text class="note" x="{x1 - 4}" y="{y - 5}" text-anchor="end">'
                f"{escape(guide.label)}</text>"
            )
        else:
            x = px(guide.value)
            out.append(f'<line class="guide" x1="{x}" y1="{y0}" x2="{x}" y2="{y1}"/>')
            out.append(f'<text class="note" x="{x + 4}" y="{y1 + 12}">{escape(guide.label)}</text>')
    for item in series:
        coords = [(px(x), py(y)) for x, y in item.points]
        if item.line and len(coords) > 1:
            path = " ".join(f"{x},{y}" for x, y in coords)
            out.append(f'<polyline class="line {item.css}" points="{path}"/>')
        for index, (x, y) in enumerate(coords):
            if item.dots:
                out.append(f'<circle class="dot {item.css}" cx="{x}" cy="{y}" r="3"/>')
            label = item.labels[index] if index < len(item.labels) else ""
            if label:
                out.append(_label(x, y, label, x1, "note"))
    for marker in markers:
        x, y = px(marker.x), py(marker.y)
        out.append(f'<circle class="mark {marker.css}" cx="{x}" cy="{y}" r="6"/>')
        out.append(_label(x, y + 9, marker.label, x1, "note strong"))
    out.append("</svg>")
    return "".join(out)


def _label(x: float, y: float, text: str, right_edge: float, css: str) -> str:
    """A point label to the right of the point, or to its left near the right edge."""
    if x > right_edge - 90:
        return (
            f'<text class="{css}" x="{x - 7}" y="{y - 5}" text-anchor="end">{escape(text)}</text>'
        )
    return f'<text class="{css}" x="{x + 7}" y="{y - 5}">{escape(text)}</text>'


def legend(entries: Sequence[tuple[str, str]]) -> str:
    """HTML legend: (css class, name) pairs, shown above a chart."""
    items = "".join(
        f'<span class="key"><span class="swatch {css}"></span>{escape(name)}</span>'
        for css, name in entries
    )
    return f'<div class="legend">{items}</div>'


def percent(value: float) -> str:
    return f"{value * 100:.0f}%"


def nice_ticks(low: float, high: float, count: int = 5) -> list[float]:
    """Ticks on round numbers (1, 2, 2.5 or 5 times a power of ten), about `count`."""
    if high <= low:
        return [low]
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    first = math.ceil(low / step - 1e-9) * step
    ticks = []
    value = first
    while value <= high + 1e-9:
        ticks.append(round(value, 10))
        value += step
    return ticks
