"""The Calls page: an investigation workspace (filters, call list, transcript, findings).

The page ships the redacted calls as JSON inside a <script type="application/json">
element; the script in static.py builds every piece of it with `textContent`, so a
transcript cannot inject markup. Large batches keep the most important calls first.
"""

from __future__ import annotations

import itertools
import json
from html import escape
from typing import TYPE_CHECKING, Any

from voxassure.report.facts import audit_crumb, rule_info, rule_order
from voxassure.report.ui import VERDICT_BADGE, dot, num, page_head, route
from voxassure.schema import Call, Outcome, Severity, Speaker, Verdict, VerdictKind

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

MAX_EXPLORER_CALLS = 3000


def _priority(verdict: Verdict, review_ids: frozenset[str]) -> int:
    if any(
        f.severity is Severity.CRITICAL and f.outcome is Outcome.VIOLATION for f in verdict.findings
    ):
        return 0
    if verdict.verdict is VerdictKind.FAIL:
        return 1
    if verdict.verdict is VerdictKind.ESCALATE:
        return 2
    return 3 if verdict.call_id in review_ids else 4


def chosen(r: ReportInputs, limit: int | None = None) -> list[Verdict]:
    """Every call if the batch is small enough; otherwise the most important first
    (critical, FAIL, ESCALATE, review sample), kept in batch order."""
    limit = MAX_EXPLORER_CALLS if limit is None else limit
    if len(r.verdicts) <= limit:
        return r.verdicts
    ranked = sorted(
        range(len(r.verdicts)), key=lambda i: (_priority(r.verdicts[i], r.review_ids), i)
    )
    return [r.verdicts[i] for i in sorted(ranked[:limit])]


def segments(text: str, spans: list[tuple[int, int, str]]) -> list[list[str]]:
    """The text cut at every span edge: [piece, "rules covering it" or ""]."""
    edges = {0, len(text)}
    for start, end, _ in spans:
        edges.update((max(0, min(start, len(text))), max(0, min(end, len(text)))))
    cuts = sorted(edges)
    pieces: list[list[str]] = []
    for start, end in itertools.pairwise(cuts):
        if start == end:
            continue
        rules = ",".join(sorted({rule for s, e, rule in spans if s <= start and end <= e}))
        if pieces and pieces[-1][1] == rules:
            pieces[-1][0] += text[start:end]
        else:
            pieces.append([text[start:end], rules])
    return pieces or [["", ""]]


def _event_text(event: Any) -> str:
    parts = (event.type, event.name or "", event.result or "", f"by {event.by}" if event.by else "")
    return " ".join(part for part in parts if part)


def _flag(outcomes: set[str]) -> str:
    """v: the turn holds a violation; u: only uncertain findings; "": nothing."""
    if Outcome.VIOLATION.value in outcomes:
        return "v"
    return "u" if outcomes else ""


def call_data(verdict: Verdict, call: Call) -> dict[str, Any]:
    spans: dict[int, list[tuple[int, int, str]]] = {}
    flagged: dict[int, set[str]] = {}
    texts = {turn.idx: turn.text for turn in call.turns}
    for finding in verdict.findings:
        if finding.turn_idx is None:
            continue
        flagged.setdefault(finding.turn_idx, set()).add(finding.outcome.value)
        if finding.span is not None:
            spans.setdefault(finding.turn_idx, []).append((*finding.span, finding.rule))
    turns = [
        {
            "i": turn.idx,
            "sp": "A" if turn.speaker is Speaker.AGENT else "C",
            "seg": segments(turn.text, spans.get(turn.idx, [])),
            "ts": turn.t_start,
            "asr": turn.asr_conf,
            "flag": _flag(flagged.get(turn.idx, set())),
        }
        for turn in sorted(call.turns, key=lambda t: (t.idx, t.speaker.value))
    ]
    duration = None
    if call.started_at is not None and call.ended_at is not None:
        duration = round((call.ended_at - call.started_at).total_seconds())
    return {
        "id": verdict.call_id,
        "v": verdict.verdict.value,
        "p": call.purpose,
        "l": call.language or "",
        "av": call.agent_version,
        "t": call.started_at.isoformat() if call.started_at else "",
        "d": duration,
        "dr": list(verdict.degraded_rules),
        "f": [
            {
                "r": f.rule,
                "s": f.severity.value,
                "o": f.outcome.value,
                "tier": f.tier.value,
                "i": f.turn_idx,
                "c": f.cite,
                "k": f.confidence,
                "m": f.message,
                "e": texts.get(f.turn_idx, "")[f.span[0] : f.span[1]]
                if f.span is not None and f.turn_idx is not None
                else "",
            }
            for f in verdict.findings
        ],
        "turns": turns,
        "ev": [{"t": event.t, "x": _event_text(event)} for event in call.events or ()],
    }


def json_for_script(value: object) -> str:
    """JSON that cannot close or break out of the <script> element it sits in."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def explorer_data(r: ReportInputs) -> dict[str, Any]:
    picked = chosen(r)
    rules = {}
    for rule in rule_order(r):
        info = rule_info(r.policy, rule)
        rules[rule] = {"t": info.title, "s": info.severity, "l": info.layer, "c": info.cite,
                       "h": info.hint}  # fmt: skip
    return {
        "asr_trust": r.policy.pack.defaults.asr_trust,
        "total": len(r.verdicts),
        "rules": rules,
        "calls": [call_data(v, r.calls[v.call_id]) for v in picked],
    }


def calls_page(r: ReportInputs) -> str:
    data = explorer_data(r)
    shown = len(data["calls"])
    scope = (
        f"All {num(shown)} calls in this audit."
        if shown == len(r.verdicts)
        else f"The {num(shown)} most important of {num(len(r.verdicts))} calls (critical, failed, "
        "needing review, then the review sample). Every verdict is in out/verdicts.jsonl."
    )
    verdicts = r.statement["verdicts"]
    quick = "".join(
        f'<a class="ph-stat" href="{route("calls", verdict=key)}">{dot(kind)}'
        f'<span class="ph-stat-n">{num(verdicts[key])}</span>'
        f'<span class="ph-stat-l">{escape(label)}</span></a>'
        for key, (kind, label) in VERDICT_BADGE.items()
    )
    return (
        '<section class="page page-calls" data-page="calls" aria-labelledby="calls-title">'
        + page_head(
            "calls",
            "Calls",
            f"{escape(scope)} Transcripts are shown as Argus saw them, with personal data "
            "redacted. Highlighted words are the evidence behind a finding.",
            f"Audit · {audit_crumb(r)}",
            f'<nav class="ph-stats" aria-label="Calls by verdict">{quick}</nav>',
        )
        + '<div class="toolbar calls-toolbar" role="group" aria-label="Call filters">'
        '<label class="search"><span class="sr">Search calls</span>'
        '<input id="f-search" type="search" autocomplete="off" spellcheck="false" '
        'placeholder="Search id or words"><kbd aria-hidden="true">/</kbd></label>'
        '<div class="seg" id="f-verdict" role="group" aria-label="Verdict">'
        '<button type="button" data-v="" aria-pressed="true">All</button>'
        '<button type="button" data-v="FAIL" aria-pressed="false">Failed</button>'
        '<button type="button" data-v="ESCALATE" aria-pressed="false">Review</button>'
        '<button type="button" data-v="PASS" aria-pressed="false">Passed</button></div>'
        '<label><span class="sr">Rule</span><select id="f-rule">'
        '<option value="">Any rule</option></select></label>'
        '<label><span class="sr">Severity</span><select id="f-severity">'
        '<option value="">Any severity</option><option value="critical">Critical</option>'
        '<option value="major">Major</option><option value="minor">Minor</option></select></label>'
        '<label><span class="sr">Agent version</span><select id="f-version">'
        '<option value="">Any agent version</option></select></label>'
        '<button type="button" class="text-btn" id="f-clear" hidden>Clear filters</button>'
        "</div>"
        '<div class="workspace">'
        '<aside class="pane list-pane" aria-label="Call list">'
        '<div class="pane-head"><span class="pane-title">Calls</span>'
        '<span class="pane-meta" id="call-count" aria-live="polite"></span></div>'
        '<div id="call-list" class="call-list" role="listbox" aria-label="Calls" tabindex="0">'
        "</div>"
        '<p class="pane-foot"><kbd>j</kbd> <kbd>k</kbd> next and previous call</p></aside>'
        '<section class="pane transcript-pane" id="call-detail" aria-label="Transcript">'
        '<div class="empty"><p class="empty-title">Pick a call to read it</p>'
        "<p>The transcript appears here. Highlighted words are the evidence behind a finding; "
        "hover one to see why it was flagged.</p></div></section>"
        '<aside class="pane context-pane" id="call-findings" aria-label="Findings">'
        '<div class="empty"><p class="empty-title">Findings</p><p>What Argus found in the '
        "selected call, why it matters and what to do next.</p></div></aside>"
        "</div>"
        f'<script type="application/json" id="calls-data">{json_for_script(data)}</script>'
        "</section>"
    )
