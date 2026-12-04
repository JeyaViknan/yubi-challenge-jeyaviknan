"""Command-line entry point: `voxassure <command> [options]`."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from voxassure import __version__
from voxassure.assurance.canaries import DEMO_SALT
from voxassure.auditlog import verify_log
from voxassure.bench.env import environment
from voxassure.bench.guard import guard_latency
from voxassure.canonical import write_json
from voxassure.fuzzy.judges import Judge, RecordedJudge, judge_from_environment
from voxassure.inputs import load_inputs
from voxassure.policy.compiler import load_policy
from voxassure.runner import RunOptions, run
from voxassure.statement import pct, render

DEFAULT_PACK = Path("policies/rbi_recovery_2027.yaml")
DEFAULT_LEXICON = Path("policies/lexicon.yaml")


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
    run.add_argument("--workers", type=int, default=1, help="worker processes (same output)")
    run.add_argument(
        "--strict",
        action="store_true",
        help="exit 3 if the auditor is DEGRADED (a missed canary or an invariant breach)",
    )
    run.add_argument(
        "--no-canaries", action="store_true", help="do not inject canary calls (health unknown)"
    )

    verify = commands.add_parser("verify-log", help="check the hash chain of an audit log")
    verify.add_argument("--log", type=Path, default=Path("out/audit_log.jsonl"))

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
    )
    outcome = run(options, policy)
    for line in render(outcome.statement, outcome.metrics):
        print(line)
    return outcome.exit_code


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
    args = _build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "gen":
        return _cmd_gen(args)
    if args.command == "guard-bench":
        return _cmd_guard_bench(args)
    if args.command == "redteam":
        return _cmd_redteam(args)
    if args.command == "verify-log":
        return _cmd_verify_log(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
