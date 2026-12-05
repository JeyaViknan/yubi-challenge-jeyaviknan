"""The assurance statement: built from a run's results, printed as text, saved as JSON."""

from __future__ import annotations

from typing import Any

from voxassure.assurance.stats import wilson_interval
from voxassure.fuzzy.economics import CALLS_PER_DAY
from voxassure.policy.compiler import CompiledPolicy

SPLIT_ORDER = ("dev", "heldout", "redteam", "canary")
SPLIT_NAMES = {"dev": "dev", "heldout": "held-out", "redteam": "red-team", "canary": "canary"}


def fuzzy_summary(policy: CompiledPolicy) -> dict[str, Any]:
    models = policy.cascade.models if policy.cascade is not None else {}
    rules: dict[str, Any] = {}
    for rule in policy.fuzzy_rules:
        model = models[rule.id]
        rules[rule.id] = {
            "alpha": rule.alpha,
            "beta": rule.beta,
            "clear_below": model.clear_below,
            "fail_at": model.fail_at,
            "calibration_positives": model.calibration_positives,
            "calibration_negatives": model.calibration_negatives,
        }
    fingerprint = policy.cascade.fingerprint if policy.cascade is not None else None
    return {"judge": policy.judge.name, "cascade": fingerprint, "rules": rules}


def _pooled(metrics: dict[str, Any], rules: list[str], split: str = "all") -> dict[str, Any]:
    """Caught (FAIL+ESCALATE) recall and FAIL precision pooled over `rules`."""
    tp = fn = fail_tp = fail_fp = 0
    for rule in rules:
        scores = metrics["rules"].get(rule, {}).get(split)
        if scores is None:
            continue
        tp += scores["fail_or_escalate"]["tp"]
        fn += scores["fail_or_escalate"]["fn"]
        fail_tp += scores["fail"]["tp"]
        fail_fp += scores["fail"]["fp"]
    low, _ = wilson_interval(tp, tp + fn)
    return {
        "rules": rules,
        "planted": tp + fn,
        "caught": tp,
        "recall_caught": round(tp / (tp + fn), 4) if tp + fn else None,
        "recall_caught_wilson95_low": round(low, 4),
        "precision_fail": round(fail_tp / (fail_tp + fail_fp), 4) if fail_tp + fail_fp else None,
    }


def recall_summary(metrics: dict[str, Any], policy: CompiledPolicy) -> dict[str, Any]:
    fuzzy = sorted(rule.id for rule in policy.fuzzy_rules)
    exact = sorted(compiled.spec.id for compiled in policy.rules if compiled.spec.id not in fuzzy)
    alphas = sorted({rule.alpha for rule in policy.fuzzy_rules})
    splits = {split for scores in metrics["rules"].values() for split in scores} - {"all"}
    by_split = {
        split: {"exact": _pooled(metrics, exact, split), "fuzzy": _pooled(metrics, fuzzy, split)}
        for split in SPLIT_ORDER
        if split in splits
    }
    return {
        "exact": _pooled(metrics, exact),
        "fuzzy": _pooled(metrics, fuzzy),
        "alpha": alphas,
        "by_split": by_split,
    }


def pct(value: object) -> str:
    return "  n/a" if value is None else f"{float(str(value)) * 100:5.1f}%"


def _low(interval: object) -> object:
    return interval[0] if isinstance(interval, list) else None


def render(
    statement: dict[str, Any], metrics: dict[str, Any] | None, out_dir: str = "out"
) -> list[str]:
    """The statement as printed lines (same order as the brief's §4.2 layout). `out_dir`
    is the run's output folder, as the user gave it, for the paths the lines mention."""
    s = statement
    pack = f"{s['policy']['pack']}@{s['policy']['version']} ({s['policy']['hash'][:19]}…)"
    batch = s["batch"]
    if batch["first_day"] is None:
        span = "dates unknown"  # no call carried a start time (plain text, bare CSV)
    elif batch["first_day"] == batch["last_day"]:
        span = batch["first_day"]
    else:
        span = f"{batch['first_day']}..{batch['last_day']}"
    lines = [f"ARGUS ASSURANCE STATEMENT · batch {span} · {s['calls_audited']} calls · pack {pack}"]
    verdicts = s["verdicts"]
    lines.append("Verdicts:           " + " · ".join(f"{k} {n}" for k, n in verdicts.items()))
    severity = s["violations_by_severity"]
    lines.append(
        "Flagged:            " + ", ".join(f"{n} {k}" for k, n in severity.items())
        + "   (every finding cites a rule and, where it applies, a turn)"
    )  # fmt: skip
    breaches = len(s["invariant_breaches"])
    summary = s.get("recall_summary")
    if summary is not None:
        exact, fuzzy = summary["exact"], summary["fuzzy"]
        alpha = ", ".join(str(a) for a in summary["alpha"])
        lines.append(
            f"Exact rules (n={len(exact['rules'])}): caught {exact['caught']}/{exact['planted']}"
            f" planted violations ({pct(exact['recall_caught']).strip()}, 95% lower bound"
            f" {pct(exact['recall_caught_wilson95_low']).strip()}) · {breaches} invariant breaches"
        )
        lines.append(
            f"Fuzzy rules (n={len(fuzzy['rules'])}):  recall >= "
            f"{pct(fuzzy['recall_caught_wilson95_low']).strip()} (95% Wilson lower bound)"
            f" · precision {pct(fuzzy['precision_fail']).strip()} · alpha target {alpha}"
        )
        parts = []
        for split, pooled in summary["by_split"].items():
            exact_recall = pct(pooled["exact"]["recall_caught"]).strip()
            fuzzy_recall = pct(pooled["fuzzy"]["recall_caught"]).strip()
            parts.append(f"{SPLIT_NAMES.get(split, split)} {exact_recall} / {fuzzy_recall}")
        lines.append("Caught by split:    (exact / fuzzy) " + " · ".join(parts))
    else:
        lines.append(f"Invariants:         {breaches} breaches (no labels: recall not measured)")
        if s.get("validation") is not None:
            lines.append(_validation_line(s["validation"]))
    lines.append(_canary_line(s["canaries"], s["health"], breaches))
    lines.append(_sampling_line(s["unflagged"], out_dir))
    lines.append(_drift_line(s["drift"]))
    review = s["review"]
    lines.append(
        f"Escalated to review:{review['escalated_share'] * 100:.1f}% of calls · judge: "
        f"{s['fuzzy']['judge']} · est. judge tokens/day at {CALLS_PER_DAY // 1000}k calls: "
        f"{review['judge_tokens_per_day_estimate']['tokens']:,}"
    )
    degraded = s["degraded_rules"]
    lines.append(f"Degraded-mode rules:{' ' + ', '.join(degraded) if degraded else ' none'}")
    lines.append(f"Ingest:             {s['ingest']['errors']} malformed records skipped")
    lines.append(
        f"Incidents:          {s['incidents']} critical-violation records in {out_dir}/incidents/"
    )
    log = s["audit_log"]
    lines.append(
        f"Audit log:          {log['records']} records, head {log['head'][:16]}… "
        "(check: voxassure verify-log)"
    )
    if metrics is not None:
        lines.extend(metrics_lines(metrics))
    return lines


def _validation_line(check: dict[str, Any]) -> str:
    """Unlabelled mode: whether the policy's validation profile stands in for recall."""
    path, status = check["path"], check["status"]
    if status == "matched":
        return (
            f"Validation:         {check['calls']:,} labelled calls ({check['source']}) under this"
            f" exact policy → report.html shows their recall, marked as validation ({path})"
        )
    if status == "stale":
        return (
            f"Validation:         {path} is for another policy ({check['policy_hash'][:19]}…)"
            " → not used; re-run: voxassure validate"
        )
    if status == "invalid":
        return f"Validation:         {path} is not a validation profile → not used"
    return f"Validation:         no profile at {path} → run: voxassure validate (labelled input)"


def _canary_line(canaries: dict[str, Any] | None, health: str, breaches: int) -> str:
    because = f" · {breaches} invariant breaches" if breaches else ""
    if canaries is None:
        return f"Canaries:           not injected (--no-canaries) → AUDITOR {health}{because}"
    missed = canaries["missed_rules"]
    return (
        f"Canaries:           {canaries['caught']}/{canaries['planted']} caught"
        f" (deterministic rules {canaries['deterministic_caught']}/"
        f"{canaries['deterministic_planted']}) → AUDITOR {health}"
        + (f" · missed: {', '.join(missed)}" if missed else "")
        + because
    )


def _sampling_line(unflagged: dict[str, Any], out_dir: str = "out") -> str:
    bound = unflagged.get("bound")
    if bound is None:
        return (
            f"Unflagged calls:    {unflagged['sampled']} sampled for review →"
            f" {out_dir}/review_sample.jsonl (no labels: bound = one-sided 95% Clopper–Pearson"
            " upper limit on k found in n reviewed)"
        )
    return (
        f"Unflagged calls:    true violation rate ≤ {bound['upper_bound'] * 100:.1f}%"
        f" (one-sided 95% Clopper–Pearson, n={bound['unflagged_sampled']} sampled,"
        f" k={bound['violations_found']} found)"
    )


def _drift_line(drift: dict[str, Any]) -> str:
    alarms = drift["alarms"]
    if not alarms:
        versions = (
            "one agent version"
            if drift["baseline"] is None or not drift["checked"]
            else (f"no rule worse than on {drift['baseline']}")
        )
        return f"Drift:              none ({versions})"
    parts = []
    for alarm in alarms:
        when = ""
        if alarm["detection"] is not None:
            hours = alarm["detection"]["hours"]
            when = f", CUSUM after {alarm['detection']['calls']} calls" + (
                f" / {hours} h" if hours is not None else ""
            )
        parts.append(
            f"{alarm['rule']} on {alarm['version']}: {alarm['rate'] * 100:.1f}% vs "
            f"{alarm['baseline_rate'] * 100:.1f}% on {drift['baseline']} (z={alarm['z']}{when})"
        )
    return "Drift:              ALARM · " + " · ".join(parts)


def metrics_lines(metrics: dict[str, Any]) -> list[str]:
    lines = ["Per-rule recall (all labelled calls; FAIL / FAIL+ESCALATE) and precision (FAIL):"]
    rules = metrics["rules"]
    for rule in sorted(rules):
        scores = rules[rule]["all"]
        fail, either = scores["fail"], scores["fail_or_escalate"]
        if fail["tp"] + fail["fn"] == 0:
            continue
        lines.append(
            f"  {rule:<4} n={fail['tp'] + fail['fn']:<4} recall {pct(fail['recall'])} / "
            f"{pct(either['recall'])}  (95% lower bound {pct(_low(either['recall_ci95']))})"
            f"  precision {pct(fail['precision'])}"
        )
    unevaluated = metrics["unevaluated_rules"]
    if unevaluated:
        lines.append(f"Labelled but not in this pack: {', '.join(str(r) for r in unevaluated)}")
    return lines
