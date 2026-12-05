"""Argus command line: `voxassure <command> [options]` (the command keeps the package name)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from voxassure import __version__
from voxassure.adapters.jsonl import read_jsonl
from voxassure.assurance.canaries import DEMO_SALT
from voxassure.assurance.validation import build_profile, profile_path
from voxassure.auditlog import verify_log
from voxassure.bench.env import environment
from voxassure.bench.guard import guard_latency
from voxassure.canonical import write_json
from voxassure.eval.metrics import evaluate, load_labels
from voxassure.explain import explain_lines, find_verdict, redacted_call
from voxassure.fuzzy.judges import Judge, RecordedJudge, judge_from_environment
from voxassure.inputs import load_inputs
from voxassure.policy.compiler import load_policy
from voxassure.policy.dsl import load_pack
from voxassure.runner import RunOptions, labels_path, run
from voxassure.schema import Verdict
from voxassure.statement import metrics_lines, pct, render

DEFAULT_PACK = Path("policies/rbi_recovery_2027.yaml")
DEFAULT_LEXICON = Path("policies/lexicon.yaml")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voxassure", description=__doc__)
    parser.add_argument("--version", action="version", version=f"Argus {__version__} (voxassure)")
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
    run.add_argument("--workers", type=int, default=1, help="worker processes (same output)")
    run.add_argument(
        "--strict",
        action="store_true",
        help="exit 3 if the auditor is DEGRADED (a missed canary or an invariant breach)",
    )
    run.add_argument(
        "--no-canaries", action="store_true", help="do not inject canary calls (health unknown)"
    )
    run.add_argument(
        "--validation",
        type=Path,
        default=None,
        help="validation profile used when the input has no labels "
        "(default: <pack>.validation.json next to the pack)",
    )

    verify = commands.add_parser("verify-log", help="check the hash chain of an audit log")
    verify.add_argument("--log", type=Path, default=Path("out/audit_log.jsonl"))

    validate = commands.add_parser(
        "validate",
        help="audit a labelled data set and write the policy's validation profile",
    )
    validate.add_argument(
        "--input", type=Path, default=Path("data/sample"), help="labelled input directory"
    )
    validate.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    validate.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")
    validate.add_argument(
        "--out", type=Path, default=None, help="profile file (default: <pack>.validation.json)"
    )
    validate.add_argument(
        "--work", type=Path, default=Path("out/validation"), help="folder for the labelled run"
    )
    validate.add_argument("--workers", type=int, default=1, help="worker processes (same output)")

    bench = commands.add_parser("guard-bench", help="time the inline guard's checks")
    bench.add_argument("--input", type=Path, default=Path("data/sample"), help="input directory")
    bench.add_argument("--min-checks", type=int, default=100_000)
    bench.add_argument(
        "--out", type=Path, default=Path("bench/results/guard_latency.json"), help="result file"
    )
    bench.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    bench.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")

    suite = commands.add_parser(
        "bench", help="throughput, scaling, a 100k-call day, quality, assurance, 10x projection"
    )
    suite.add_argument("--input", type=Path, default=Path("data/sample"), help="labelled input")
    suite.add_argument("--day-calls", type=int, default=100_000, help="size of the generated day")
    suite.add_argument("--day-workers", type=int, default=4, help="workers for the day run")
    suite.add_argument(
        "--day-batch-calls",
        type=int,
        default=20_000,
        help="largest borrower-partitioned batch the day is split into (bounds memory)",
    )
    suite.add_argument(
        "--workers", default="1,2,4", help="worker counts for the scaling runs (comma list)"
    )
    suite.add_argument("--seed", type=int, default=20261205, help="seed of the generated day")
    suite.add_argument("--out-dir", type=Path, default=Path("bench/results"))
    suite.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")
    suite.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON, help="cue lexicon YAML")

    evaluate = commands.add_parser(
        "eval", help="score a finished run's verdicts against labels (writes metrics.json)"
    )
    evaluate.add_argument("--out", type=Path, default=Path("out"), help="the run's out/ folder")
    evaluate.add_argument("--labels", type=Path, required=True, help="labels JSONL file")

    explain = commands.add_parser("explain", help="one call's verdict, finding by finding")
    explain.add_argument("call_id")
    explain.add_argument("--out", type=Path, default=Path("out"), help="the run's out/ folder")
    explain.add_argument(
        "--input", type=Path, default=None, help="input folder, to show the redacted evidence"
    )
    explain.add_argument("--pack", type=Path, default=DEFAULT_PACK, help="policy pack YAML")

    gen = commands.add_parser("gen", help="generate a labelled synthetic data set")
    gen.add_argument("--seed", type=int, default=20261204)
    gen.add_argument("--n-calls", type=int, default=3000)
    gen.add_argument(
        "--families",
        choices=("dev", "heldout", "redteam", "sample", "canary"),
        default="sample",
        help="template families: dev A-F, held-out G-J, red-team RT1-RT7, the sample mix, "
        "or the canary set (one call per rule; --n-calls is ignored)",
    )
    gen.add_argument("--out", type=Path, default=Path("data/sample"))

    redteam = commands.add_parser("redteam", help="audit the red-team families, count evasions")
    redteam.add_argument("--seed", type=int, default=None, help="default: the recorded seed")
    redteam.add_argument("--n-calls", type=int, default=None, help="default: 1400")
    redteam.add_argument("--workers", type=int, default=1, help="worker processes (same result)")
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
    options = RunOptions(
        input=args.input,
        out=args.out,
        workers=args.workers,
        canaries=not args.no_canaries,
        canary_salt=os.environ.get("VOXASSURE_CANARY_SALT", DEMO_SALT),
        strict=args.strict,
        validation=args.validation or profile_path(args.pack),
    )
    outcome = run(options, policy)
    for line in render(outcome.statement, outcome.metrics, args.out.as_posix()):
        print(line)
    return outcome.exit_code


def _cmd_validate(args: argparse.Namespace) -> int:
    if not labels_path(args.input).exists():
        print(f"error: {args.input} has no labels file; validation needs labelled calls")
        return 2
    policy = load_policy(args.pack, args.lexicon)
    outcome = run(RunOptions(input=args.input, out=args.work, workers=args.workers), policy)
    if outcome.metrics is None:  # pragma: no cover - the labels were checked above
        return 2
    target = args.out or profile_path(args.pack)
    write_json(target, build_profile(outcome.statement, outcome.metrics, args.input.as_posix()))
    summary = outcome.statement["recall_summary"]
    exact, fuzzy = summary["exact"], summary["fuzzy"]
    print(f"Validation profile for {outcome.statement['policy']['hash'][:19]}… written to {target}")
    print(
        f"{outcome.metrics['calls_scored']:,} labelled calls · exact rules caught "
        f"{pct(exact['recall_caught']).strip()} · language-model rules caught "
        f"{pct(fuzzy['recall_caught']).strip()}"
    )
    return 0


def _cmd_verify_log(args: argparse.Namespace) -> int:
    check = verify_log(args.log)
    if check.ok:
        print(f"OK: {check.records} records, chain intact, head {check.head}")
        return 0
    print(f"TAMPERED: record {check.first_bad_index}: {check.reason}")
    return 1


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


def _cmd_bench(args: argparse.Namespace) -> int:
    from voxassure.bench.suite import BenchOptions, run_benchmarks

    options = BenchOptions(
        input=args.input,
        out_dir=args.out_dir,
        day_calls=args.day_calls,
        day_workers=args.day_workers,
        day_batch_calls=args.day_batch_calls,
        worker_counts=tuple(int(w) for w in args.workers.split(",")),
        seed=args.seed,
    )
    results = run_benchmarks(load_policy(args.pack, args.lexicon), options)
    throughput = results["throughput.json"]
    one_day = throughput["day"]
    print(
        f"Day: {one_day['calls']:,} calls in {one_day['batches']} borrower-partitioned batches, "
        f"{one_day['wall_s']} s on {one_day['workers']} "
        f"workers · {one_day['calls_per_core_s']} calls per core-second · peak RSS "
        f"{one_day['peak_rss_mib']['process']} MiB (largest worker "
        f"{one_day['peak_rss_mib']['largest_worker']} MiB)"
    )
    scaled = throughput["scaling"]
    runs = " · ".join(f"{r['workers']}w {r['wall_s']} s" for r in scaled["runs"])
    same = scaled["outputs_identical"]
    print(f"Scaling on {scaled['calls']:,} calls: {runs} · identical outputs: {same}")
    print(f"Hash chain: {throughput['hash_chain']['records_per_s']:,} records/s")
    tenfold = results["projection.json"]["tenfold"]
    print(
        f"10x: {tenfold['cores_peak']} cores at peak, {tenfold['escalations_per_day']:,} "
        f"escalations/day, {tenfold['reviewers_needed']:,} reviewers, "
        f"{tenfold['judge_tokens_per_day']:,} judge tokens/day"
    )
    print(f"Wrote {', '.join(sorted(results))} to {args.out_dir}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    verdicts, errors = read_jsonl(args.out / "verdicts.jsonl", Verdict)
    if errors:
        print(f"unreadable verdicts: {errors[0].as_dict()}", file=sys.stderr)
        return 1
    metrics = evaluate(verdicts, load_labels(args.labels))
    write_json(args.out / "metrics.json", metrics)
    for line in metrics_lines(metrics):
        print(line)
    print(f"Wrote {args.out / 'metrics.json'}")
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    verdict = find_verdict(args.out / "verdicts.jsonl", args.call_id)
    if verdict is None:
        print(f"{args.call_id}: no verdict in {args.out / 'verdicts.jsonl'}", file=sys.stderr)
        return 1
    call = redacted_call(args.input, args.call_id) if args.input is not None else None
    for line in explain_lines(verdict, load_pack(args.pack), call):
        print(line)
    return 0


def _cmd_gen(args: argparse.Namespace) -> int:
    # Imported here, not at the top: the auditor must never load the held-out or red-team
    # families (invariant I11), and `voxassure run` shares this module.
    from voxassure.gen.sample import generate_set

    if args.families == "canary":
        from voxassure.gen.canaries import canary_dataset

        dataset = canary_dataset(args.seed)
    else:
        dataset = generate_set(args.families, args.seed, args.n_calls)
    dataset.write(args.out)
    print(f"wrote {len(dataset.calls)} calls, {len(dataset.accounts)} accounts to {args.out}")
    return 0


def _cmd_redteam(args: argparse.Namespace) -> int:
    from voxassure.eval.redteam import REDTEAM_CALLS, REDTEAM_SEED, redteam_report  # (I11)

    seed = REDTEAM_SEED if args.seed is None else args.seed
    n_calls = REDTEAM_CALLS if args.n_calls is None else args.n_calls
    report = redteam_report(load_policy(args.pack, args.lexicon), seed, n_calls, args.workers)
    write_json(args.out, report)
    print(f"Red team: {report['calls']} calls, evasion = target violation with no finding")
    for name, family in report["families"].items():
        print(
            f"  {name:<4} {family['attack']:<18}"
            f" evaded {family['evaded']:>3}/{family['planted']:<3}"
            f" ({pct(family['evasion_rate'])}) · violating calls passed"
            f" {family['violating_calls_passed']:>2}/{family['violating_calls']:<3}"
            f" · targets {','.join(family['targets'])}"
        )
    overall = report["overall"]
    print(f"  all{'':<20} evaded {overall['evaded']}/{overall['planted']} · written to {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one command. A missing input file or folder is a usage error: one line on
    stderr and exit code 2, not a traceback."""
    args = _build_parser().parse_args(argv)
    try:
        return _dispatch(args)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"voxassure: error: {exc}", file=sys.stderr)
        return 2


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "gen":
        return _cmd_gen(args)
    if args.command == "eval":
        return _cmd_eval(args)
    if args.command == "explain":
        return _cmd_explain(args)
    if args.command == "bench":
        return _cmd_bench(args)
    if args.command == "guard-bench":
        return _cmd_guard_bench(args)
    if args.command == "redteam":
        return _cmd_redteam(args)
    if args.command == "verify-log":
        return _cmd_verify_log(args)
    if args.command == "validate":
        return _cmd_validate(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
