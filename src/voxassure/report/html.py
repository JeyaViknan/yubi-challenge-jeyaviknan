"""report.html: one audit as a single self-contained Argus page.

Five views in one file, switched by the URL fragment (#overview, #rules, #calls,
#integrity, #detection): an overview that answers "can I trust this, how bad is it,
where do I look", the rules with their detection quality, an investigation workspace
for single calls, Argus's self-checks with agent drift, and detection quality with the
cascade's calibration and cost. Without JavaScript the views simply stack.

No external assets and no network: inline CSS, inline SVG, a small vanilla script, the
call data as JSON inside the page, and a Content-Security-Policy that forbids loading
anything. Transcripts are the redacted ones the auditor saw (I5). The page has no clock
time in it, so the same run writes the same bytes (I2).
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from voxassure.policy.compiler import CompiledPolicy
from voxassure.report.detection import detection_page
from voxassure.report.explorer import call_data, calls_page, segments
from voxassure.report.integrity import integrity_page
from voxassure.report.overview import overview_page
from voxassure.report.rules import rules_page
from voxassure.report.static import CSS, JS
from voxassure.report.ui import dot, period, route
from voxassure.schema import Call, Verdict

__all__ = ["CSP", "ReportInputs", "call_data", "render_report", "segments", "write_report"]

CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
PRODUCT = "Argus"
NAV = (
    ("overview", "Overview"),
    ("rules", "Rules"),
    ("calls", "Calls"),
    ("integrity", "Integrity"),
    ("detection", "Detection"),
)
LOGO = (
    '<svg class="logo" viewBox="0 0 20 20" aria-hidden="true">'
    '<path d="M1.75 10C4.4 5.6 7.1 4 10 4s5.6 1.6 8.25 6C15.6 14.4 12.9 16 10 16s-5.6-1.6-8.25-6Z" '
    'fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>'
    '<circle cx="10" cy="10" r="2.6" fill="currentColor"/></svg>'
)


@dataclass(frozen=True)
class ReportInputs:
    statement: dict[str, Any]
    metrics: dict[str, Any] | None
    verdicts: list[Verdict]
    calls: dict[str, Call]  # redacted business calls, by id
    policy: CompiledPolicy
    canaries: dict[str, Any] | None  # canary_report(), with its rows
    review_ids: frozenset[str]


def write_report(path: Path, inputs: ReportInputs) -> None:
    path.write_text(render_report(inputs), encoding="utf-8", newline="\n")


def render_report(r: ReportInputs) -> str:
    batch = r.statement["batch"]
    title = f"{PRODUCT} · audit {period(batch['first_day'], batch['last_day'])}"
    pages = "".join(
        [overview_page(r), rules_page(r), calls_page(r), integrity_page(r), detection_page(r)]
    )
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="color-scheme" content="dark">'
        f'<meta name="generator" content="{PRODUCT} {escape(r.statement["auditor_version"])}">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head>"
        '<body data-page="overview">'
        f"{_topbar(r)}<main>{pages}</main>{_footer(r)}"
        '<div id="tip" class="tip" role="tooltip" hidden></div>'
        f"<script>{JS}</script></body></html>\n"
    )


def _topbar(r: ReportInputs) -> str:
    s = r.statement
    health = s["health"]
    kind = {"HEALTHY": "ok", "DEGRADED": "bad"}.get(health, "neutral")
    label = {"HEALTHY": "Healthy", "DEGRADED": "Degraded", "UNKNOWN": "Not self-checked"}
    current = ' aria-current="page"'
    links = "".join(
        f'<a href="{route(name)}" data-nav="{name}"{current if name == "overview" else ""}>'
        f"{text}</a>"
        for name, text in NAV
    )
    policy = s["policy"]
    return (
        '<header class="topbar"><div class="topbar-in">'
        f'<a class="brand" href="{route("overview")}">{LOGO}<span>{PRODUCT}</span></a>'
        f'<nav class="nav" aria-label="Views">{links}</nav>'
        '<div class="context">'
        f'<span class="ctx-item">{escape(policy["pack"])} {escape(policy["version"])}</span>'
        f'<span class="ctx-item">{escape(period(s["batch"]["first_day"], s["batch"]["last_day"]))}'
        "</span>"
        f'<a class="health-pill {kind}" href="{route("integrity")}" data-health="{escape(health)}">'
        f"{dot(kind)}{escape(label.get(health, health))}</a></div></div></header>"
    )


def _footer(r: ReportInputs) -> str:
    s = r.statement
    return (
        '<footer class="foot"><p>'
        f"{PRODUCT} {escape(s['auditor_version'])} · generated from this run's outputs · "
        f'policy <span class="mono">{escape(s["policy"]["hash"][:19])}…</span> · audit log head '
        f'<span class="mono">{escape(s["audit_log"]["head"][:16])}…</span></p>'
        "<p>Self-contained: no network access and no external assets. Personal data in "
        "transcripts is redacted.</p></footer>"
    )
