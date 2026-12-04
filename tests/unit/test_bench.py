"""Benchmark helpers: percentiles, environment capture, the guard latency run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.helpers import policy
from voxassure.bench.env import environment
from voxassure.bench.guard import guard_latency, percentile
from voxassure.cli import main
from voxassure.inputs import load_inputs
from voxassure.pipeline import BatchInputs


def test_nearest_rank_percentile() -> None:
    values = [float(v) for v in range(1, 101)]  # 1..100
    assert percentile(values, 0.50) == 50
    assert percentile(values, 0.99) == 99
    assert percentile(values, 1.0) == 100
    assert percentile([7.0], 0.99) == 7
    with pytest.raises(ValueError, match="no values"):
        percentile([], 0.5)


def test_environment_is_captured() -> None:
    env = environment()
    assert env["cores"] >= 1
    assert env["python"].startswith("3.12")
    assert env["packages"]["numpy"]
    assert isinstance(env["docker"], bool)


def test_guard_latency_times_enough_checks(small_sample: Path) -> None:
    batch = load_inputs(small_sample).batch
    result = guard_latency(policy(), batch, min_checks=500)
    assert result["checks"] >= 500
    us = result["microseconds"]
    assert 0 < us["p50"] <= us["p95"] <= us["p99"] <= us["max"]
    assert 0 < result["blocked_share"] < 1


def test_guard_latency_needs_agent_turns() -> None:
    with pytest.raises(ValueError, match="no agent turns"):
        guard_latency(policy(), BatchInputs(calls=[]), min_checks=1)


def test_guard_bench_command_writes_a_result(small_sample: Path, tmp_path: Path) -> None:
    out = tmp_path / "guard.json"
    args = ["guard-bench", "--input", str(small_sample), "--min-checks", "100", "--out", str(out)]
    assert main(args) == 0
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["checks"] >= 100
    assert result["environment"]["cores"] >= 1
