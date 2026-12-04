"""Command-line entry point: `voxassure <command> [options]`."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from voxassure import __version__
from voxassure.assurance.stats import wilson_interval
from voxassure.bench.env import environment
from voxassure.bench.guard import guard_latency
from voxassure.canonical import write_json, write_jsonl
from voxassure.eval.metrics import evaluate, load_labels
from voxassure.fuzzy.economics import CALLS_PER_DAY, judge_tokens, tokens_per_day
from voxassure.fuzzy.judges import Judge, RecordedJudge, judge_from_environment
from voxassure.inputs import load_inputs
from voxassure.pipeline import run_batch
from voxassure.policy.compiler import CompiledPolicy, load_policy
from voxassure.schema import Outcome, Severity

DEFAULT_PACK = Path("policies/rbi_recovery_2027.yaml")
DEFAULT_LEXICON = Path("policies/lexicon.yaml")
SPLIT_ORDER = ("dev", "heldout", "redteam", "canary")
SPLIT_NAMES = {"dev": "dev", "heldout": "held-out", "redteam": "red-team", "canary": "canary"}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voxassure", description=__doc__)
    parser.add_argument("--version", action="version", version=f"voxassure {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="audit a batch of calls and write out/")
    run.add_argument("--input", type=Path, default=Path("data/sample"), help="input directory")
    run.add_argument("--out", type=Path, default=Path("out"), help="output directory")
    run.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    run.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")
    run.add_argument(
        "--judge-recorded",
        type=Path,
        default=None,
        help="replay T3 decisions from this JSONL file (default: human review queue, or the "
        "HTTP judge at $VOXASSURE_JUDGE_URL if set)",
    )

    bench = commands.add_parser("guard-bench", help="time the inline guard's checks")
    bench.add_argument("--input", type=Path, default=Path("data/sample"), help="input directory")
    bench.add_argument("--min-checks", type=int, default=100_000)
    bench.add_argument(
        "--out", type=Path, default=Path("bench/results/guard_latency.json"), help="result file"
    )
    bench.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    bench.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")

    gen = commands.add_parser("gen", help="generate a labelled synthetic data set")
    gen.add_argument("--seed", type=int, default=20261204)
    gen.add_argument("--n-calls", type=int, default=3000)
    gen.add_argument(
        "--families",
        choices=("dev", "heldout", "redteam", "sample"),
        default="sample",
        help="template families: dev A-F, held-out G-J, red-team RT1-RT7, or the sample mix",
    )
    gen.add_argument("--out", type=Path, default=Path("data/sample"))

    redteam = commands.add_parser("redteam", help="audit the red-team families, count evasions")
    redteam.add_argument("--seed", type=int, default=None, help="default: the recorded seed")
    redteam.add_argument("--n-calls", type=int, default=None, help="default: 1400")
    redteam.add_argument(
        "--out", type=Path, default=Path("bench/results/redteam.json"), help="result file"
    )
    redteam.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    redteam.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")
    return parser


def _judge(args: argparse.Namespace) -> Judge:
    if args.judge_recorded is not None:
        return RecordedJudge(args.judge_recorded)
    return judge_from_environment()


def _cmd_run(args: argparse.Namespace) -> int:
    policy = load_policy(args.pack, args.lexicon, _judge(args))
    loaded = load_inputs(args.input)
    result = run_batch(loaded.batch, policy)
    n_calls = len(result.verdicts)

    verdict_counts = Counter(v.verdict.value for v in result.verdicts)
    verdicts = {kind: verdict_counts.get(kind, 0) for kind in ("PASS", "FAIL", "ESCALATE")}
    severity_counts: Counter[str] = Counter()
    for verdict in result.verdicts:
        for finding in verdict.findings:
            if finding.outcome is Outcome.VIOLATION:
                severity_counts[finding.severity.value] += 1
    degraded = sorted({rule for v in result.verdicts for rule in v.degraded_rules})
    requests, tokens = judge_tokens(result.verdicts, loaded.batch.calls)
    escalated_share = verdicts["ESCALATE"] / n_calls if n_calls else 0.0

    write_jsonl(args.out / "verdicts.jsonl", [v.model_dump(mode="json") for v in result.verdicts])
    write_jsonl(args.out / "ingest_errors.jsonl", [e.as_dict() for e in loaded.errors])
    statement = {
        "auditor_version": __version__,
        "policy": {
            "pack": policy.pack.pack,
            "version": policy.pack.version,
            "hash": policy.policy_hash,
        },
        "calls_audited": len(result.verdicts),
        "ingest": {
            "errors": len(loaded.errors),
            "duplicates_dropped": result.ingest.duplicates,
            "conflicts": len(result.ingest.conflicts),
        },
        "verdicts": verdicts,
        "violations_by_severity": {s.value: severity_counts.get(s.value, 0) for s in Severity},
        "degraded_rules": degraded,
        "fuzzy": _fuzzy_summary(policy),
        "review": {
            "escalated_share": round(escalated_share, 4),
            "judge_requests": requests,
            "judge_tokens_estimate": tokens,
            "judge_tokens_per_day_estimate": {
                "calls_per_day": CALLS_PER_DAY,
                "tokens": tokens_per_day(tokens, n_calls),
                "method": "characters / 4 proxy over rubric, turn and previous customer turn",
            },
        },
    }
    labels_path = args.input / "labels.jsonl"
    metrics = None
    recall_summary: dict[str, Any] | None = None
    if labels_path.exists():
        # Labelled mode. Labels are read only here, after every verdict has been written.
        metrics = evaluate(result.verdicts, load_labels(labels_path))
        write_json(args.out / "metrics.json", metrics)
        recall_summary = _recall_summary(metrics, policy)
        statement["recall_summary"] = recall_summary
    write_json(args.out / "assurance.json", statement)

    pack = f"{policy.pack.pack}@{policy.pack.version} ({policy.policy_hash[:19]}…)"
    print(f"ASSURANCE STATEMENT · {n_calls} calls · pack {pack}")
    print(
        "Verdicts:           " + " · ".join(f"{kind} {count}" for kind, count in verdicts.items())
    )
    print(
        "Flagged:            "
        + ", ".join(f"{severity_counts.get(s.value, 0)} {s.value}" for s in Severity)
        + "   (every finding cites a rule and, where it applies, a turn)"
    )
    if recall_summary is not None:
        _print_recall_summary(recall_summary)
    print(
        f"Escalated to review:{escalated_share * 100:.1f}% of calls · judge: {policy.judge.name}"
        f" · est. judge tokens/day at {CALLS_PER_DAY // 1000}k calls: "
        f"{tokens_per_day(tokens, n_calls):,}"
    )
    print(f"Degraded-mode rules:{' ' + ', '.join(degraded) if degraded else ' none'}")
    print(f"Ingest:             {len(loaded.errors)} malformed records skipped")
    if metrics is not None:
        _print_metrics(metrics)
    return 0


def _fuzzy_summary(policy: CompiledPolicy) -> dict[str, Any]:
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


def _recall_summary(metrics: dict[str, Any], policy: CompiledPolicy) -> dict[str, Any]:
    fuzzy = sorted(rule.id for rule in policy.fuzzy_rules)
    exact = sorted(compiled.spec.id for compiled in policy.rules if compiled.spec.id not in fuzzy)
    alphas = sorted({rule.alpha for rule in policy.fuzzy_rules})
    splits = sorted({split for scores in metrics["rules"].values() for split in scores} - {"all"})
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


def _print_recall_summary(summary: dict[str, Any]) -> None:
    exact, fuzzy = summary["exact"], summary["fuzzy"]
    alpha = ", ".join(str(a) for a in summary["alpha"])
    print(
        f"Exact rules (n={len(exact['rules'])}):  caught {exact['caught']}/{exact['planted']}"
        f" planted violations ({_pct(exact['recall_caught']).strip()}, 95% lower bound"
        f" {_pct(exact['recall_caught_wilson95_low']).strip()})"
    )
    print(
        f"Fuzzy rules (n={len(fuzzy['rules'])}):  recall >= "
        f"{_pct(fuzzy['recall_caught_wilson95_low']).strip()} (95% Wilson lower bound)"
        f" · precision {_pct(fuzzy['precision_fail']).strip()} · alpha target {alpha}"
    )
    parts = []
    for split, pooled in summary["by_split"].items():
        exact_recall = _pct(pooled["exact"]["recall_caught"]).strip()
        fuzzy_recall = _pct(pooled["fuzzy"]["recall_caught"]).strip()
        parts.append(f"{SPLIT_NAMES.get(split, split)} {exact_recall} / {fuzzy_recall}")
    print("Caught by split:    (exact / fuzzy) " + " · ".join(parts))


def _print_metrics(metrics: dict[str, Any]) -> None:
    rules = metrics["rules"]
    print("Per-rule recall (all labelled calls; FAIL / FAIL+ESCALATE) and precision (FAIL):")
    for rule in sorted(rules):
        scores = rules[rule]["all"]
        fail, either = scores["fail"], scores["fail_or_escalate"]
        if fail["tp"] + fail["fn"] == 0:
            continue
        print(
            f"  {rule:<4} n={fail['tp'] + fail['fn']:<4} recall {_pct(fail['recall'])} / "
            f"{_pct(either['recall'])}  (95% lower bound {_pct(_low(either['recall_ci95']))})"
            f"  precision {_pct(fail['precision'])}"
        )
    unevaluated = metrics["unevaluated_rules"]
    if unevaluated:
        print(f"Labelled but not in this pack: {', '.join(str(r) for r in unevaluated)}")


def _pct(value: object) -> str:
    return "  n/a" if value is None else f"{float(str(value)) * 100:5.1f}%"


def _low(interval: object) -> object:
    return interval[0] if isinstance(interval, list) else None


def _cmd_guard_bench(args: argparse.Namespace) -> int:
    policy = load_policy(args.pack, args.lexicon)
    loaded = load_inputs(args.input)
    result = guard_latency(policy, loaded.batch, args.min_checks)
    result["input"] = str(args.input)
    result["environment"] = environment()
    write_json(args.out, result)
    us = result["microseconds"]
    print(
        f"Inline guard: {result['checks']:,} checks · p50 {us['p50']} µs · p95 {us['p95']} µs"
        f" · p99 {us['p99']} µs · max {us['max']} µs (target p99 <= 1000 µs)"
    )
    print(f"Blocked lines: {result['blocked_share'] * 100:.1f}% · written to {args.out}")
    return 0


def _cmd_gen(args: argparse.Namespace) -> int:
    # Imported here, not at the top: the auditor must never load the held-out or red-team
    # families (invariant I11), and `voxassure run` shares this module.
    from voxassure.gen.sample import generate_set

    dataset = generate_set(args.families, args.seed, args.n_calls)
    dataset.write(args.out)
    print(f"wrote {len(dataset.calls)} calls, {len(dataset.accounts)} accounts to {args.out}")
    return 0


def _cmd_redteam(args: argparse.Namespace) -> int:
    from voxassure.eval.redteam import REDTEAM_CALLS, REDTEAM_SEED, redteam_report  # (I11)

    seed = REDTEAM_SEED if args.seed is None else args.seed
    n_calls = REDTEAM_CALLS if args.n_calls is None else args.n_calls
    report = redteam_report(load_policy(args.pack, args.lexicon), seed, n_calls)
    write_json(args.out, report)
    print(f"Red team: {report['calls']} calls, evasion = target violation with no finding")
    for name, family in report["families"].items():
        print(
            f"  {name:<4} {family['attack']:<18}"
            f" evaded {family['evaded']:>3}/{family['planted']:<3}"
            f" ({_pct(family['evasion_rate'])}) · violating calls passed"
            f" {family['violating_calls_passed']:>2}/{family['violating_calls']:<3}"
            f" · targets {','.join(family['targets'])}"
        )
    overall = report["overall"]
    print(f"  all{'':<20} evaded {overall['evaded']}/{overall['planted']} · written to {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "gen":
        return _cmd_gen(args)
    if args.command == "guard-bench":
        return _cmd_guard_bench(args)
    if args.command == "redteam":
        return _cmd_redteam(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
