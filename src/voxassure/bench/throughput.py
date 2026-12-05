"""Offline audit throughput: the full `run` (ingest, redaction, audit, assurance, report,
audit log) timed on the sample at several worker counts, on a generated 100k-call day,
and the audit log's hash-chain rate on its own.

CPU time is user + system time of this process and its reaped children (the forked
workers), from `resource.getrusage`. Peak RSS is `ru_maxrss`: the largest resident size
this process reached, and separately the largest any single child reached (not a sum).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import resource
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import voxassure
from voxassure.auditlog import chain
from voxassure.canonical import sha256_hex
from voxassure.policy.compiler import CompiledPolicy
from voxassure.runner import RunOptions, RunOutcome, run

CHAIN_RECORDS = 100_000
DAY_BATCH_CALLS = 20_000


@dataclass(frozen=True)
class TimedRun:
    calls: int
    wall_s: float
    cpu_s: float
    outcome: RunOutcome


def cpu_seconds() -> float:
    """User + system CPU seconds of this process and its reaped children so far."""
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return own.ru_utime + own.ru_stime + children.ru_utime + children.ru_stime


def peak_rss_mib() -> dict[str, float]:
    """Peak resident memory of this process and of its largest child, in MiB."""
    unit = 1 if sys.platform == "darwin" else 1024  # bytes on macOS, KiB on Linux

    def mib(who: int) -> float:
        return round(resource.getrusage(who).ru_maxrss * unit / 2**20, 1)

    return {"process": mib(resource.RUSAGE_SELF), "largest_worker": mib(resource.RUSAGE_CHILDREN)}


def tree_digest(folder: Path) -> str:
    """One hash over every file under `folder`: relative path and bytes, in sorted order."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def timed_run(policy: CompiledPolicy, input_dir: Path, out: Path, workers: int) -> TimedRun:
    if out.exists():
        shutil.rmtree(out)
    cpu_before = cpu_seconds()
    started = time.perf_counter()
    outcome = run(RunOptions(input=input_dir, out=out, workers=workers), policy)
    wall = time.perf_counter() - started
    cpu = cpu_seconds() - cpu_before
    return TimedRun(outcome.statement["calls_audited"], wall, cpu, outcome)


def _rate(calls: int, seconds: float) -> float:
    return round(calls / seconds, 1) if seconds > 0 else 0.0


def scaling(
    policy: CompiledPolicy, input_dir: Path, worker_counts: list[int], scratch: Path
) -> tuple[dict[str, Any], TimedRun]:
    """The full run at each worker count, and whether every output file came out identical.
    Also returns the first (lowest worker count) run, for the quality numbers."""
    rows = []
    first: TimedRun | None = None
    for workers in worker_counts:
        out = scratch / f"workers_{workers}"
        timed = timed_run(policy, input_dir, out, workers)
        first = first or timed
        rows.append(
            {
                "workers": workers,
                "wall_s": round(timed.wall_s, 2),
                "calls_per_s": _rate(timed.calls, timed.wall_s),
                "speedup": round(first.wall_s / timed.wall_s, 2),
                "output_sha256": tree_digest(out),
            }
        )
    assert first is not None
    return {
        "input": str(input_dir),
        "calls": first.calls,
        "runs": rows,
        "outputs_identical": len({row["output_sha256"] for row in rows}) == 1,
        "single_worker": {
            "calls_per_s": _rate(first.calls, first.wall_s),
            "cpu_ms_per_call": round(first.cpu_s / first.calls * 1000, 3),
        },
    }, first


def generate_day(n_calls: int, seed: int, folder: Path) -> None:
    """Write an unlabelled day of `n_calls` generated calls (the sample's family mix).

    The generator runs in a child process: it is evaluation code the auditor never imports
    (invariant I11), and its memory must not count towards the audit's peak RSS."""
    command = [sys.executable, "-m", "voxassure", "gen", "--families", "sample"]
    command += ["--seed", str(seed), "--n-calls", str(n_calls), "--out", str(folder)]
    package_root = str(Path(voxassure.__file__).resolve().parents[1])
    path = os.pathsep.join(filter(None, [package_root, os.environ.get("PYTHONPATH")]))
    env = {**os.environ, "PYTHONPATH": path}
    subprocess.run(command, check=True, capture_output=True, env=env)
    (folder / "labels.jsonl").unlink()  # a production day has no labels


def split_by_borrower(folder: Path, parts: int, scratch: Path) -> list[Path]:
    """Split a day's calls into `parts` input folders by a hash of borrower_id, as a stream
    partitioned by borrower would be. Every call of a borrower lands in the same part, so
    cross-call state (R9) is complete inside each part. Accounts and preferences are copied
    whole. The hash is salted so it is independent of the worker partition inside a run."""
    if parts <= 1:
        return [folder]
    targets = [scratch / f"day_part_{index}" for index in range(parts)]
    lines: list[list[str]] = [[] for _ in range(parts)]
    with (folder / "calls.jsonl").open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            key = record.get("borrower_id") or record.get("call_id") or line
            lines[int(sha256_hex(f"day-part:{key}")[:8], 16) % parts].append(line)
    for target, part in zip(targets, lines, strict=True):
        target.mkdir(parents=True)
        (target / "calls.jsonl").write_text("".join(part), encoding="utf-8")
        for name in ("accounts.jsonl", "preferences.jsonl"):
            if (folder / name).exists():
                shutil.copyfile(folder / name, target / name)
    return targets


def day(
    policy: CompiledPolicy,
    n_calls: int,
    workers: int,
    seed: int,
    scratch: Path,
    batch_calls: int = DAY_BATCH_CALLS,
) -> dict[str, Any]:
    """A generated day, audited as borrower-partitioned batches of at most `batch_calls`.

    One batch holds all its calls in memory (17 to 29 MiB per 1k calls in the parent at 10k
    to 20k calls, plus the workers), so a 100k-call day as one batch does not fit a small
    laptop next to other work; partitioning by borrower is the scale design (Kafka by
    borrower_id), and it leaves every verdict unchanged (tests/unit/test_bench.py checks
    this)."""
    folder = scratch / "day_input"
    generate_day(n_calls, seed, folder)
    parts = split_by_borrower(folder, max(1, math.ceil(n_calls / batch_calls)), scratch)
    sizes: list[int] = []
    statements: list[dict[str, Any]] = []
    wall = cpu = 0.0
    for part in parts:
        timed = timed_run(policy, part, scratch / "day_out", workers)
        sizes.append(timed.calls)
        statements.append(timed.outcome.statement)
        wall += timed.wall_s
        cpu += timed.cpu_s
        # The outcome holds the whole batch (calls and verdicts). Release it before the next
        # batch runs, or the parent ends up holding the whole day and the peak memory
        # measured here is no longer the peak of one batch.
        del timed
    calls = sum(sizes)
    verdicts = {
        kind: sum(statement["verdicts"][kind] for statement in statements)
        for kind in ("PASS", "FAIL", "ESCALATE")
    }
    return {
        "calls": calls,
        "seed": seed,
        "workers": workers,
        "batches": len(sizes),
        "largest_batch_calls": max(sizes),
        "wall_s": round(wall, 1),
        "calls_per_s": _rate(calls, wall),
        "cpu_s": round(cpu, 1),
        "cpu_ms_per_call": round(cpu / calls * 1000, 3),
        "calls_per_core_s": _rate(calls, cpu),
        "peak_rss_mib": peak_rss_mib(),
        "verdicts": verdicts,
        "escalated_share": round(verdicts["ESCALATE"] / calls, 4),
        "judge_requests": sum(st["review"]["judge_requests"] for st in statements),
        "judge_tokens_estimate": sum(st["review"]["judge_tokens_estimate"] for st in statements),
        "audit_log_records": sum(st["audit_log"]["records"] for st in statements),
        "health": sorted({statement["health"] for statement in statements}),
    }


def chain_rate(records: int = CHAIN_RECORDS) -> dict[str, Any]:
    """Records per second for hashing the audit log chain (one core, sequential)."""
    rows = [
        {
            "type": "verdict",
            "call_id": f"c_{index:07d}",
            "verdict": "PASS",
            "verdict_hash": sha256_hex(str(index)),
            "violations": [],
        }
        for index in range(records)
    ]
    started = time.perf_counter()
    chain(rows)
    seconds = time.perf_counter() - started
    rate = _rate(records, seconds)
    return {"records": records, "seconds": round(seconds, 3), "records_per_s": rate}
