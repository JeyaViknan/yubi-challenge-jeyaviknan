"""Command-line entry point: `voxassure <command> [options]`."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from voxassure import __version__
from voxassure.canonical import write_json, write_jsonl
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
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
