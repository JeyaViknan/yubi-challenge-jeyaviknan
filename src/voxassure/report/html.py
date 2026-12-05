"""report.html: one audit as a single self-contained Argus page.

Five views in one file, switched by the URL fragment (#overview, #rules, #calls,
#integrity, #detection), inside a console shell: a sidebar that always shows which
audit this is, how healthy Argus was on it and where each section stands, and a main
area where every page has the same anatomy (header, key figures, panels). Without
JavaScript the views simply stack.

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

from voxassure.assurance.validation import ProfileCheck
from voxassure.policy.compiler import CompiledPolicy
from voxassure.report.detection import detection_page
from voxassure.report.explorer import call_data, calls_page, segments
from voxassure.report.facts import audit_crumb, by_version
from voxassure.report.integrity import integrity_page
from voxassure.report.overview import overview_page
from voxassure.report.rules import rules_page
from voxassure.report.static import CSS, JS
from voxassure.report.ui import dot, num, period, route
from voxassure.schema import Call, Verdict

__all__ = ["CSP", "ReportInputs", "call_data", "render_report", "segments", "write_report"]

CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
PRODUCT = "Argus"
LOGO = (
    # Two marks: a watchful lid over a pupil. It also reads as a signal over a point, the
    # call being watched.
    '<svg class="logo" viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M3 13.5C5.8 8.6 8.8 6.5 12 6.5s6.2 2.1 9 7" fill="none" stroke="#0b2545" '
    'stroke-width="2.2" stroke-linecap="round"/>'
    '<circle cx="12" cy="14.5" r="3.2" fill="#0066cc"/></svg>'
)


def _icon(paths: str) -> str:
    return (
        '<svg class="nav-ico" viewBox="0 0 16 16" aria-hidden="true" fill="none" '
        'stroke="currentColor" stroke-width="1.4" stroke-linecap="round" '
        f'stroke-linejoin="round">{paths}</svg>'
    )


ICONS = {
    "overview": _icon(
        '<rect x="2" y="2" width="5" height="5" rx="1"/><rect x="9" y="2" width="5" height="5" '
        'rx="1"/><rect x="2" y="9" width="5" height="5" rx="1"/><rect x="9" y="9" width="5" '
        'height="5" rx="1"/>'
    ),
    "rules": _icon('<path d="M6 4h8M6 8h8M6 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01"/>'),
    "calls": _icon('<path d="M2 8h1M4.5 5.5v5M7 3v10M9.5 5v6M12 6.5v3M14 8h.01"/>'),
    "integrity": _icon(
        '<path d="M8 1.8 13.5 4v4c0 3.1-2.3 5.3-5.5 6.3C4.8 13.3 2.5 11.1 2.5 8V4Z"/>'
        '<path d="m5.6 8 1.7 1.7 3.2-3.4"/>'
    ),
    "detection": _icon(
        '<circle cx="8" cy="8" r="6"/><circle cx="8" cy="8" r="3"/><circle cx="8" cy="8" r=".6"/>'
    ),
}
HEALTH = {
    "HEALTHY": ("ok", "Self-checks passed"),
    "DEGRADED": ("bad", "Self-check failed"),
    "UNKNOWN": ("neutral", "Not self-checked"),
}


@dataclass(frozen=True)
class ReportInputs:
    statement: dict[str, Any]
    metrics: dict[str, Any] | None
    verdicts: list[Verdict]
    calls: dict[str, Call]  # redacted business calls, by id
    policy: CompiledPolicy
    canaries: dict[str, Any] | None  # canary_report(), with its rows
    review_ids: frozenset[str]
    validation: ProfileCheck | None = None  # unlabelled runs: the policy's validation profile
    guard: dict[str, list[dict[str, Any]]] | None = None  # lines the inline guard would stop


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
        '<meta name="color-scheme" content="light">'
        f'<meta name="generator" content="{PRODUCT} {escape(r.statement["auditor_version"])}">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head>"
        '<body data-page="overview"><div class="app">'
        f'{_sidebar(r)}<main class="main" id="main">{pages}</main></div>'
        '<div id="tip" class="tip" role="tooltip" hidden></div>'
        f"<script>{JS}</script></body></html>\n"
    )


def _sidebar(r: ReportInputs) -> str:
    s = r.statement
    health = s["health"]
    kind, label = HEALTH.get(health, ("neutral", health))
    # A passing audit needs no standing notice (the Integrity dot says it); a failed or
    # unchecked one keeps it in view on every page, because every number depends on it.
    notice = (
        ""
        if health == "HEALTHY"
        else f'<a class="side-health {kind}" href="{route("integrity")}">{dot(kind)}'
        f"{escape(label)}</a>"
    )
    verdicts = s["verdicts"]
    need = verdicts["FAIL"] + verdicts["ESCALATE"]
    versions = len(by_version(r))
    counts = {
        "rules": (num(len(r.policy.rules)), "rules in the pack"),
        "calls": (num(need), "calls failed or need review"),
    }
    links = []
    for name, text in (
        ("overview", "Overview"),
        ("rules", "Rules"),
        ("calls", "Calls"),
        ("integrity", "Integrity"),
        ("detection", "Detection"),
    ):
        extra = ""
        if name in counts:
            value, meaning = counts[name]
            extra = f'<span class="nav-n" title="{escape(meaning)}">{value}</span>'
        elif name == "integrity":
            extra = dot(kind, label)
        current = ' aria-current="page"' if name == "overview" else ""
        links.append(
            f'<a href="{route(name)}" data-nav="{name}"{current}>{ICONS[name]}'
            f'<span class="nav-label">{text}</span>{extra}</a>'
        )
    policy = s["policy"]
    return (
        f'<aside class="side" aria-label="Argus" data-health="{escape(health)}">'
        f'<a class="brand" href="{route("overview")}">{LOGO}<span>{PRODUCT}</span></a>'
        '<div class="ctx"><p class="ctx-label">Audit</p>'
        f'<p class="ctx-title">{escape(audit_crumb(r))}</p>'
        f'<p class="ctx-sub">{num(s["calls_audited"])} calls · {versions} agent '
        f"version{'s' if versions != 1 else ''}</p>"
        f'<p class="ctx-sub">Pack {escape(policy["pack"])} {escape(policy["version"])}</p></div>'
        f'<nav class="nav" aria-label="Sections">{"".join(links)}</nav>'
        + notice
        + '<div class="side-foot">'
        f"<p>{PRODUCT} {escape(s['auditor_version'])}</p>"
        f'<p>Policy <span class="mono">{escape(policy["hash"][7:19])}</span></p>'
        f'<p>Log head <span class="mono">{escape(s["audit_log"]["head"][:12])}</span></p>'
        "<p>Offline · no external assets · transcripts redacted</p></div></aside>"
    )
