"""Numbers the report pages share, derived from one run's verdicts, calls and statement.

Nothing here is stored history. A report covers one batch, so every "trend" is within
the batch: by day of the audit period and by agent version.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from voxassure.assurance.stats import wilson_interval
from voxassure.policy.compiler import CompiledPolicy
from voxassure.policy.dsl import FuzzyRule, WindowCountRule
from voxassure.report.ui import period
from voxassure.schema import Call, Outcome, Severity, Verdict, VerdictKind
from voxassure.system_rules import CONFLICT, INCOMPLETE, LOW_ASR

if TYPE_CHECKING:
    from voxassure.report.html import ReportInputs

SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}
SYSTEM_TITLES = {
    CONFLICT: "Conflicting records for the same call",
    INCOMPLETE: "Inputs missing, so the call cannot be vouched for",
    LOW_ASR: "Evidence rests on low-confidence speech recognition",
}
LAYER_NAMES = {
    "exact": "Exact rule",
    "fuzzy": "Language model cascade",
    "cross-call": "Across calls",
    "system": "Input check",
}
SPLIT_LABELS = {
    "dev": ("Familiar phrasing", "development families A-F, used to build the rules"),
    "heldout": ("Unseen phrasing", "held-out families G-J, never used to build or tune"),
    "redteam": ("Attacks", "red-team families written to evade detection"),
    "canary": ("Canaries", "known-violating calls planted by Argus"),
    "all": ("All labelled calls", "every labelled call in this batch"),
}


@dataclass(frozen=True)
class RuleInfo:
    id: str
    title: str
    severity: str
    layer: str  # exact | fuzzy | cross-call | system
    cite: str
    hint: str  # what the agent should do instead (the pack's guard hint)


def audit_crumb(r: ReportInputs) -> str:
    """The audit's name in the shell and page headers: its period."""
    batch = r.statement["batch"]
    return period(batch["first_day"], batch["last_day"])


def rule_info(policy: CompiledPolicy, rule_id: str) -> RuleInfo:
    compiled = policy.rule(rule_id)
    if compiled is None:
        title = SYSTEM_TITLES.get(rule_id, rule_id)
        layer = "system" if rule_id in SYSTEM_TITLES else "exact"
        return RuleInfo(rule_id, title, Severity.CRITICAL.value, layer, "", "")
    spec = compiled.spec
    if isinstance(spec, FuzzyRule):
        layer = "fuzzy"
    elif isinstance(spec, WindowCountRule):
        layer = "cross-call"
    else:
        layer = "exact"
    return RuleInfo(spec.id, spec.title, spec.severity.value, layer, spec.cite, spec.guard_hint)


SYSTEM_MECHANISMS = {
    CONFLICT: "Two records of the same call disagree, so neither can be trusted alone.",
    INCOMPLETE: "An input the call's rules need is missing, so those rules fail closed.",
    LOW_ASR: "The evidence turn was transcribed with low confidence, so a person checks it.",
}


SPECIAL_WORDS = {"pii": "PII", "sms_sent": "SMS sent"}


def _words(names: tuple[str, ...] | list[str], last: str = "or") -> str:
    words = [SPECIAL_WORDS.get(name, name.replace("_", " ")) for name in names]
    if len(words) == 1:
        return words[0]
    return f"{', '.join(words[:-1])} {last} {words[-1]}"


def _turns(n: int) -> str:
    return f"{n} agent turn{'s' * (n != 1)}"


def mechanism(policy: CompiledPolicy, rule_id: str) -> str:
    """How the rule is checked, in one plain sentence built from the pack's own parameters."""
    compiled = policy.rule(rule_id)
    if compiled is None:
        return SYSTEM_MECHANISMS.get(rule_id, "")
    spec: Any = compiled.spec
    kind = spec.kind
    if kind == "metadata":
        return (
            f"Reads the call's start time in its own time zone: it must fall between "
            f"{spec.window_start} and {spec.window_end}, outside any window the borrower "
            "asked to avoid."
        )
    if kind == "first_turn":
        return f"Reads the agent's first turn, which must contain {_words(spec.require, 'and')}."
    if kind == "bounded_existence":
        within = _turns(spec.within_agent_turns)
        return f"Looks for {_words([spec.require])} within the first {within}."
    if kind == "precedence":
        return f"Requires {_words([spec.require])} before any {_words(spec.before)}."
    if kind == "grounded_claims":
        return f"Compares every {_words(spec.claims)} the agent states with the account record."
    if kind == "eventual":
        event = ""
        if spec.or_event is not None:
            parts = [spec.or_event.type, spec.or_event.template, spec.or_event.name]
            event = f", or a matching event ({_words([p for p in parts if p], 'and')})"
        return f"Requires {_words([spec.require])} before the call ends{event}."
    if kind == "bounded_response":
        after = f", and no {_words([spec.then_absent])} may follow" if spec.then_absent else ""
        return (
            f"Once {_words([spec.trigger])} is heard, the agent must {_words(spec.response)} "
            f"within {_turns(spec.within_agent_turns)}{after}."
        )
    if kind == "absence":
        return f"Flags any agent turn containing {_words(spec.forbid)}."
    if kind == "absence_after":
        unless = f" unless {_words([spec.unless])} came first" if spec.unless else ""
        return f"After {_words([spec.trigger])}, no {_words(spec.forbid)} may follow{unless}."
    if kind == "window_count":
        limits = "; ".join(f"at most {x.max_calls} in {x.window_hours} h" for x in spec.limits)
        return f"Counts calls to the same borrower across the batch: {limits}."
    if kind == "fuzzy":
        return (
            f"Scores each {spec.speaker} turn with cue words ({_words(spec.cues, 'and')}) and a "
            "trained classifier; calibrated thresholds decide clear, review or violation."
        )
    if kind == "overlap":
        return (
            f"Uses turn timings: an agent turn that starts {spec.min_overlap_s:g} s or more before "
            f"a customer turn showing {_words(spec.trigger)} has ended is talking over them."
        )
    return ""


def rule_order(r: ReportInputs) -> list[str]:
    """Rules of the pack in pack order, then system rules and labelled-only rules seen."""
    in_pack = [compiled.spec.id for compiled in r.policy.rules]
    seen = {f.rule for v in r.verdicts for f in v.findings}
    labelled = set((r.metrics or {}).get("rules", {}))
    return in_pack + sorted((seen | labelled) - set(in_pack))


@dataclass(frozen=True)
class RuleActivity:
    info: RuleInfo
    evaluated: int  # calls where the rule was evaluated
    violating: int  # calls with a violation of the rule
    uncertain: int  # calls with only an uncertain finding for the rule
    by_day: tuple[int, ...]  # violating calls per audit day (same order as days())


def days(r: ReportInputs) -> list[str]:
    return sorted({c.started_at.date().isoformat() for c in r.calls.values() if c.started_at})


def _day(call: Call | None) -> str | None:
    if call is None or call.started_at is None:
        return None
    return call.started_at.date().isoformat()


def rule_activity(r: ReportInputs) -> dict[str, RuleActivity]:
    day_list = days(r)
    position = {day: index for index, day in enumerate(day_list)}
    evaluated: Counter[str] = Counter()
    violating: Counter[str] = Counter()
    uncertain: Counter[str] = Counter()
    per_day: dict[str, list[int]] = {}
    for verdict in r.verdicts:
        for rule in verdict.rules_evaluated:
            evaluated[rule] += 1
        outcomes: dict[str, set[Outcome]] = {}
        for finding in verdict.findings:
            outcomes.setdefault(finding.rule, set()).add(finding.outcome)
        day = _day(r.calls.get(verdict.call_id))
        for rule, kinds in outcomes.items():
            if Outcome.VIOLATION in kinds:
                violating[rule] += 1
                if day is not None:
                    per_day.setdefault(rule, [0] * len(day_list))[position[day]] += 1
            elif Outcome.UNCERTAIN in kinds:
                uncertain[rule] += 1
    return {
        rule: RuleActivity(
            rule_info(r.policy, rule),
            evaluated[rule],
            violating[rule],
            uncertain[rule],
            tuple(per_day.get(rule, [0] * len(day_list))),
        )
        for rule in rule_order(r)
    }


def calls_with_critical(verdicts: list[Verdict]) -> int:
    return sum(
        1
        for v in verdicts
        if any(
            f.severity is Severity.CRITICAL and f.outcome is Outcome.VIOLATION for f in v.findings
        )
    )


@dataclass(frozen=True)
class Bucket:
    label: str
    calls: int
    failed: int
    review: int

    @property
    def fail_share(self) -> float:
        return self.failed / self.calls if self.calls else 0.0

    @property
    def review_share(self) -> float:
        return self.review / self.calls if self.calls else 0.0


def _buckets(pairs: list[tuple[str, Verdict]], order: list[str]) -> list[Bucket]:
    counts: dict[str, Counter[str]] = {key: Counter() for key in order}
    for key, verdict in pairs:
        counts.setdefault(key, Counter())[verdict.verdict.value] += 1
    return [
        Bucket(
            key,
            sum(counts[key].values()),
            counts[key][VerdictKind.FAIL.value],
            counts[key][VerdictKind.ESCALATE.value],
        )
        for key in order
        if counts[key]
    ]


def by_day(r: ReportInputs) -> list[Bucket]:
    pairs = [(day, v) for v in r.verdicts if (day := _day(r.calls.get(v.call_id))) is not None]
    return _buckets(pairs, days(r))


def by_version(r: ReportInputs) -> list[Bucket]:
    """Agent versions in order of their first call (the drift check's baseline first)."""
    first: dict[str, datetime | None] = {}
    pairs = []
    for verdict in r.verdicts:
        call = r.calls.get(verdict.call_id)
        if call is None:
            continue
        version = call.agent_version
        pairs.append((version, verdict))
        known = first.get(version)
        if version not in first or (
            call.started_at is not None and (known is None or call.started_at < known)
        ):
            first[version] = call.started_at
    order = sorted(first, key=lambda v: (first[v] is None, first[v] or datetime.min, v))
    return _buckets(pairs, order)


def review_reasons(r: ReportInputs) -> list[tuple[RuleInfo, int]]:
    """Calls that ended ESCALATE, counted per rule with an uncertain finding (a call can
    have several reasons), most common first."""
    counts: Counter[str] = Counter()
    for verdict in r.verdicts:
        if verdict.verdict is not VerdictKind.ESCALATE:
            continue
        for rule in sorted({f.rule for f in verdict.findings if f.outcome is Outcome.UNCERTAIN}):
            counts[rule] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [(rule_info(r.policy, rule), n) for rule, n in ranked]


@dataclass(frozen=True)
class Quality:
    """Labelled detection quality and where it was measured: on this batch's labels, or
    (unlabelled runs) on the policy's validation run under the same policy hash."""

    source: str  # "batch" | "validation"
    rules: dict[str, Any]  # rule -> split -> scores, as in metrics.json
    recall_summary: dict[str, Any] | None
    unevaluated: list[str]
    calls: int  # labelled calls behind the numbers
    calls_by_split: dict[str, int]

    @property
    def validated(self) -> bool:
        return self.source == "validation"


def quality(r: ReportInputs) -> Quality | None:
    if r.metrics is not None:
        return Quality(
            "batch",
            r.metrics["rules"],
            r.statement.get("recall_summary"),
            list(r.metrics.get("unevaluated_rules") or []),
            int(r.metrics.get("calls_scored", 0)),
            _calls_by_split(r.metrics),
        )
    check = r.validation
    if check is None or check.profile is None:
        return None
    profile = check.profile
    return Quality(
        "validation",
        profile["rules"],
        profile["recall_summary"],
        list(profile.get("unevaluated_rules") or []),
        int(profile["data"]["calls"]),
        {str(k): int(v) for k, v in profile["data"].get("calls_by_split", {}).items()},
    )


def _calls_by_split(metrics: dict[str, Any]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for family in (metrics.get("by_family") or {}).values():
        counts[family["split"]] += family["calls"]
    return dict(counts)


@dataclass(frozen=True)
class SplitCatch:
    split: str
    caught: int
    planted: int
    low: float  # Wilson 95% lower bound

    @property
    def rate(self) -> float:
        return self.caught / self.planted if self.planted else 0.0


def split_catch(
    summary: dict[str, Any] | None, layers: tuple[str, ...] = ("exact", "fuzzy")
) -> list[SplitCatch]:
    """Caught (FAIL or ESCALATE) over planted violations per data split, pooled over the
    given rule layers, from a recall summary (the statement's, or a validation profile's)."""
    if not summary:
        return []
    out = []
    for split in ("dev", "heldout", "redteam"):
        pooled = summary["by_split"].get(split)
        if pooled is None:
            continue
        caught = sum(pooled[layer]["caught"] for layer in layers)
        planted = sum(pooled[layer]["planted"] for layer in layers)
        if planted:
            out.append(SplitCatch(split, caught, planted, wilson_interval(caught, planted)[0]))
    return out
