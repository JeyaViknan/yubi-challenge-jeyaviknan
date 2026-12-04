"""`voxassure bench`: run every offline benchmark and write bench/results/*.json.

Order matters for the memory numbers: the 100k-call day runs first, so the peak RSS it
reports is its own and not the leftover of an earlier step.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxassure.bench.env import environment
from voxassure.bench.projection import projection
from voxassure.bench.quality import assurance, quality
from voxassure.bench.throughput import (
    CHAIN_RECORDS,
    DAY_BATCH_CALLS,
    chain_rate,
    day,
    peak_rss_mib,
    scaling,
)
from voxassure.canonical import write_json
from voxassure.policy.compiler import CompiledPolicy


@dataclass(frozen=True)
class BenchOptions:
    input: Path
    out_dir: Path
    day_calls: int = 100_000
    day_workers: int = 4
    worker_counts: tuple[int, ...] = (1, 2, 4)
    seed: int = 20261205
    chain_records: int = CHAIN_RECORDS
    day_batch_calls: int = DAY_BATCH_CALLS


def run_benchmarks(policy: CompiledPolicy, options: BenchOptions) -> dict[str, dict[str, Any]]:
    """Run the benchmarks; returns {file name: result} after writing each file."""
    env = environment()
    with tempfile.TemporaryDirectory(prefix="voxassure-bench-") as tmp:
        scratch = Path(tmp)
        before_day = peak_rss_mib()["process"]
        day_result = day(
            policy,
            options.day_calls,
            options.day_workers,
            options.seed,
            scratch,
            options.day_batch_calls,
        )
        day_result["rss_before_day_mib"] = before_day
        scaled, first = scaling(policy, options.input, list(options.worker_counts), scratch)
    chain = chain_rate(options.chain_records)
    labels = options.input / "labels.jsonl"

    throughput = {"day": day_result, "scaling": scaled, "hash_chain": chain}
    results: dict[str, dict[str, Any]] = {"throughput.json": throughput}
    if first.outcome.metrics is not None:
        results["quality.json"] = quality(policy, first.outcome, labels)
    results["assurance.json"] = assurance(first.outcome)

    calls = day_result["largest_batch_calls"]  # the peak comes from the largest batch
    grown = day_result["peak_rss_mib"]["process"] - before_day
    measured = {
        "cpu_ms_per_call": day_result["cpu_ms_per_call"],
        "day_calls_per_s": day_result["calls_per_s"],
        "escalated_share": day_result["escalated_share"],
        "judge_tokens_per_call": round(
            day_result["judge_tokens_estimate"] / day_result["calls"], 2
        ),
        "chain_records_per_s": chain["records_per_s"],
        "rss_base_mib": before_day,
        "rss_mib_per_1k_calls": round(grown / calls * 1000, 2),
    }
    results["projection.json"] = projection(measured)

    for name, result in results.items():
        result["environment"] = {
            **env,
            "seed": options.seed,
            "input": str(options.input),
            "day_calls": options.day_calls,
            "day_workers": options.day_workers,
            "day_batch_calls": options.day_batch_calls,
        }
        write_json(options.out_dir / name, result)
    return results
