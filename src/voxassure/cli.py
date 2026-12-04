"""Command-line entry point: `voxassure <command> [options]`."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from voxassure import __version__
from voxassure.canonical import write_json, write_jsonl
from voxassure.eval.metrics import evaluate, load_labels
from voxassure.gen.generate import generate
from voxassure.inputs import load_inputs
from voxassure.pipeline import run_batch
from voxassure.policy.compiler import load_policy
from voxassure.schema import Outcome, Severity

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

    gen = commands.add_parser("gen", help="generate a labelled synthetic data set")
    gen.add_argument("--seed", type=int, default=20261204)
    gen.add_argument("--n-calls", type=int, default=3000)
    gen.add_argument("--out", type=Path, default=Path("data/sample"))
    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    policy = load_policy(args.pack, args.lexicon)
    loaded = load_inputs(args.input)
    result = run_batch(loaded.batch, policy)

    verdict_counts = Counter(v.verdict.value for v in result.verdicts)
    verdicts = {kind: verdict_counts.get(kind, 0) for kind in ("PASS", "FAIL", "ESCALATE")}
    severity_counts: Counter[str] = Counter()
    for verdict in result.verdicts:
        for finding in verdict.findings:
            if finding.outcome is Outcome.VIOLATION:
                severity_counts[finding.severity.value] += 1
    degraded = sorted({rule for v in result.verdicts for rule in v.degraded_rules})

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
    }
    labels_path = args.input / "labels.jsonl"
    metrics = None
    if labels_path.exists():
        # Labelled mode. Labels are read only here, after every verdict has been written.
        metrics = evaluate(result.verdicts, load_labels(labels_path))
        write_json(args.out / "metrics.json", metrics)
    write_json(args.out / "assurance.json", statement)

    pack = f"{policy.pack.pack}@{policy.pack.version} ({policy.policy_hash[:19]}…)"
    print(f"ASSURANCE STATEMENT · {len(result.verdicts)} calls · pack {pack}")
    print(
        "Verdicts:           " + " · ".join(f"{kind} {count}" for kind, count in verdicts.items())
    )
    print(
        "Violations:         "
        + ", ".join(f"{severity_counts.get(s.value, 0)} {s.value}" for s in Severity)
        + "   (every finding cites a rule and, where it applies, a turn)"
    )
    print(f"Degraded-mode rules:{' ' + ', '.join(degraded) if degraded else ' none'}")
    print(f"Ingest:             {len(loaded.errors)} malformed records skipped")
    if metrics is not None:
        _print_metrics(metrics)
    return 0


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


def _cmd_gen(args: argparse.Namespace) -> int:
    dataset = generate(args.seed, args.n_calls)
    dataset.write(args.out)
    print(f"wrote {len(dataset.calls)} calls, {len(dataset.accounts)} accounts to {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "gen":
        return _cmd_gen(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
