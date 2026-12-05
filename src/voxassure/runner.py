"""`voxassure run`: audit a batch and write every output in out/.

    load inputs → inject canaries (blind) → audit (pipeline) → split canaries out →
    assurance layer (canary health, review sample and bound, drift, self-checks) →
    incidents, audit log, statement, report.html; labels are read last, only in
    labelled mode. Without labels, the policy's validation profile (if its hash matches)
    stands in for recall, marked as validation results in the report.

The auditor proper is `pipeline.run_batch`; everything around it is the assurance
layer and never changes a verdict (I11, I12).
"""

from __future__ import annotations

import shutil
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from voxassure import __version__
from voxassure.assurance.canaries import DEMO_SALT, canary_report, inject, make_canaries, split
from voxassure.assurance.drift import drift_alarms
from voxassure.assurance.sampling import (
    FORMULA,
    review_records,
    review_sample,
    sampling_bound,
)
from voxassure.assurance.selfcheck import invariant_breaches
from voxassure.assurance.validation import ProfileCheck, load_profile
from voxassure.auditlog import write_log
from voxassure.canonical import canonical_json, sha256_hex, write_json, write_jsonl
from voxassure.eval.metrics import evaluate, load_labels
from voxassure.fuzzy.economics import CALLS_PER_DAY, judge_tokens, tokens_per_day
from voxassure.guard import stopped_lines
from voxassure.incidents import incident_records
from voxassure.ingest import IngestResult
from voxassure.inputs import LoadedInputs, load_inputs
from voxassure.pipeline import run_batch
from voxassure.policy.compiler import CompiledPolicy
from voxassure.report.html import ReportInputs, write_report
from voxassure.schema import Call, Outcome, Severity, Verdict
from voxassure.statement import fuzzy_summary, recall_summary

EXIT_DEGRADED = 3


@dataclass(frozen=True)
class RunOptions:
    input: Path
    out: Path
    workers: int = 1
    canaries: bool = True
    canary_salt: str = DEMO_SALT
    strict: bool = False
    validation: Path | None = None  # profile used when the input has no labels


@dataclass(frozen=True)
class RunOutcome:
    statement: dict[str, Any]
    metrics: dict[str, Any] | None
    exit_code: int
    calls: dict[str, Call] = field(default_factory=dict)  # business calls, PII redacted


def labels_path(folder: Path) -> Path:
    """Where a labelled input keeps its labels. Only this module opens them, and only after
    the verdicts are written."""
    return folder / "labels.jsonl"


def run(options: RunOptions, policy: CompiledPolicy) -> RunOutcome:
    loaded = load_inputs(options.input)
    batch = loaded.batch
    registry = None
    if options.canaries:
        canary_batch, registry = make_canaries(batch, options.canary_salt)
        batch = inject(batch, canary_batch, options.canary_salt)
    result = run_batch(batch, policy, workers=options.workers)

    verdicts: list[Verdict] = result.verdicts
    canary_verdicts: list[Verdict] = []
    if registry is not None:
        verdicts, canary_verdicts = split(result.verdicts, registry)
    business_ids = {v.call_id for v in verdicts}
    redacted = {call.call_id: call for call in result.calls if call.call_id in business_ids}
    canaries = canary_report(canary_verdicts, registry, policy) if registry is not None else None

    out = options.out
    out.mkdir(parents=True, exist_ok=True)
    verdict_records = [v.model_dump(mode="json") for v in verdicts]
    write_jsonl(out / "verdicts.jsonl", verdict_records)
    write_jsonl(out / "ingest_errors.jsonl", [e.as_dict() for e in loaded.errors])
    if canaries is not None:
        write_json(out / "canaries.json", canaries)

    batch_hash = sha256_hex("".join(sorted(v.input_hash for v in verdicts)))
    sample = review_sample(verdicts, batch_hash)
    write_jsonl(out / "review_sample.jsonl", review_records(sample))
    incidents = incident_records(verdicts, redacted, policy)
    _write_incidents(out / "incidents", incidents)
    breaches = invariant_breaches(verdicts, list(redacted.values()), policy.policy_hash)

    statement = _statement(verdicts, loaded, result.ingest, redacted, policy)
    statement["canaries"] = _canary_summary(canaries)
    statement["drift"] = drift_alarms(verdicts, redacted)
    statement["invariant_breaches"] = breaches
    statement["incidents"] = len(incidents)
    statement["unflagged"] = {"sampled": len(sample), "formula": FORMULA, "bound": None}
    statement["health"] = auditor_health(canaries, breaches)

    metrics = None
    labelled = labels_path(options.input)
    if labelled.exists():
        # Labelled mode. Labels are read only here, after every verdict has been written.
        labels = load_labels(labelled)
        metrics = evaluate(verdicts, labels)
        write_json(out / "metrics.json", metrics)
        statement["recall_summary"] = recall_summary(metrics, policy)
        statement["unflagged"]["bound"] = sampling_bound(sample, labels)
    validation: ProfileCheck | None = None
    if metrics is None and options.validation is not None:
        # Unlabelled mode: recall comes from the policy's validation run, if it matches.
        validation = load_profile(options.validation, policy.policy_hash)
        statement["validation"] = validation.summary()

    records = _log_records(verdicts, verdict_records, canaries, statement, policy, batch_hash)
    head = write_log(out / "audit_log.jsonl", records)
    statement["audit_log"] = {"records": len(records), "head": head}
    write_json(out / "assurance.json", statement)
    review_ids = frozenset(v.call_id for v in sample)
    # The report replays each call through the inline guard: which recorded agent lines it
    # would have stopped before they were spoken. Presentation only; no verdict changes.
    guarded = stopped_lines(policy, loaded.batch, business_ids)
    report = ReportInputs(
        statement, metrics, verdicts, redacted, policy, canaries, review_ids, validation, guarded
    )
    write_report(out / "report.html", report)
    exit_code = EXIT_DEGRADED if options.strict and statement["health"] == "DEGRADED" else 0
    return RunOutcome(statement, metrics, exit_code, redacted)


def _statement(
    verdicts: list[Verdict],
    loaded: LoadedInputs,
    ingested: IngestResult,
    redacted: dict[str, Call],
    policy: CompiledPolicy,
) -> dict[str, Any]:
    n_calls = len(verdicts)
    counts = Counter(v.verdict.value for v in verdicts)
    severity: Counter[str] = Counter()
    for verdict in verdicts:
        for finding in verdict.findings:
            if finding.outcome is Outcome.VIOLATION:
                severity[finding.severity.value] += 1
    business_raw = [call for call in loaded.batch.calls if call.call_id in redacted]
    requests, tokens = judge_tokens(verdicts, business_raw)
    days = sorted(c.started_at.date().isoformat() for c in redacted.values() if c.started_at)
    escalated = counts.get("ESCALATE", 0)
    return {
        "auditor_version": __version__,
        "policy": {"pack": policy.pack.pack, "version": policy.pack.version,
                   "hash": policy.policy_hash},
        "batch": {"first_day": days[0] if days else None, "last_day": days[-1] if days else None},
        "calls_audited": n_calls,
        "ingest": {"errors": len(loaded.errors), "duplicates_dropped": ingested.duplicates,
                   "conflicts": len(ingested.conflicts)},
        "verdicts": {kind: counts.get(kind, 0) for kind in ("PASS", "FAIL", "ESCALATE")},
        "violations_by_severity": {s.value: severity.get(s.value, 0) for s in Severity},
        "degraded_rules": sorted({rule for v in verdicts for rule in v.degraded_rules}),
        "fuzzy": fuzzy_summary(policy),
        "review": {
            "escalated_share": round(escalated / n_calls, 4) if n_calls else 0.0,
            "judge_requests": requests,
            "judge_tokens_estimate": tokens,
            "judge_tokens_per_day_estimate": {
                "calls_per_day": CALLS_PER_DAY,
                "tokens": tokens_per_day(tokens, n_calls),
                "method": "characters / 4 proxy over rubric, turn and previous customer turn",
            },
        },
    }  # fmt: skip


def auditor_health(canaries: dict[str, Any] | None, breaches: list[str]) -> str:
    """DEGRADED if a deterministic canary was missed or a run-time invariant check failed;
    UNKNOWN if no canaries were injected (nothing proves the auditor still works)."""
    if breaches or (canaries is not None and canaries["status"] != "HEALTHY"):
        return "DEGRADED"
    return "UNKNOWN" if canaries is None else "HEALTHY"


def _canary_summary(canaries: dict[str, Any] | None) -> dict[str, Any] | None:
    if canaries is None:
        return None
    return {key: value for key, value in canaries.items() if key != "rows"}


def _write_incidents(folder: Path, incidents: list[dict[str, Any]]) -> None:
    """Replace the folder's incident files (stale ones from an earlier run would mislead)."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for record in incidents:
        write_json(folder / f"{record['call_id']}.json", record)


def _log_records(
    verdicts: list[Verdict],
    verdict_records: list[dict[str, Any]],
    canaries: dict[str, Any] | None,
    statement: dict[str, Any],
    policy: CompiledPolicy,
    batch_hash: str,
) -> list[dict[str, Any]]:
    """What the audit log records: the run, every business verdict (by hash), the canary
    check (counts only, no ids) and the statement's numbers."""
    records: list[dict[str, Any]] = [
        {"type": "run_start", "auditor_version": __version__, "policy_hash": policy.policy_hash,
         "batch_hash": batch_hash, "calls": len(verdicts)}
    ]  # fmt: skip
    for verdict, record in zip(verdicts, verdict_records, strict=True):
        records.append({
            "type": "verdict", "call_id": verdict.call_id, "verdict": verdict.verdict.value,
            "verdict_hash": sha256_hex(canonical_json(record)),
            "violations": sorted({f.rule for f in verdict.findings
                                  if f.outcome is Outcome.VIOLATION}),
        })  # fmt: skip
    if canaries is not None:
        counts = {key: value for key, value in canaries.items() if key != "rows"}
        records.append({"type": "canary_check", **counts})
    summary = {key: statement[key] for key in ("verdicts", "health", "incidents")}
    records.append({"type": "run_end", "records": len(records) + 1, **summary})
    return records
