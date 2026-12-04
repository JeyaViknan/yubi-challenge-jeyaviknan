"""Command-line entry point: `voxassure <command> [options]`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from voxassure import __version__
from voxassure.adapters.jsonl import read_jsonl
from voxassure.canonical import write_json
from voxassure.schema import Call


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voxassure", description=__doc__)
    parser.add_argument("--version", action="version", version=f"voxassure {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="audit a batch of calls and write out/")
    run.add_argument("--input", type=Path, default=Path("data/sample"), help="input directory")
    run.add_argument("--out", type=Path, default=Path("out"), help="output directory")
    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    calls_path = args.input / "calls.jsonl"
    calls, errors = read_jsonl(calls_path, Call) if calls_path.exists() else ([], [])
    statement = {
        "auditor_version": __version__,
        "calls_audited": len(calls),
        "ingest_errors": len(errors),
        "status": "skeleton",
    }
    write_json(args.out / "assurance.json", statement)
    print(f"ASSURANCE STATEMENT · {len(calls)} calls · {len(errors)} ingest errors · skeleton")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    return 2  # unreachable: argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
