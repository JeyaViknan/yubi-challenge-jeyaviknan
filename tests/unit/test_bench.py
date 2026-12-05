"""Benchmarks: percentiles, environment capture, the guard latency run, the offline
benchmarks and the 10x projection arithmetic."""

from __future__ import annotations

import json
import weakref
from pathlib import Path

import pytest

from tests.helpers import policy
from voxassure.bench import throughput
from voxassure.bench.env import environment
from voxassure.bench.guard import guard_latency, percentile
from voxassure.bench.projection import projection
from voxassure.bench.quality import generalisation_gap
from voxassure.bench.throughput import chain_rate, peak_rss_mib, split_by_borrower, tree_digest
from voxassure.cli import main
from voxassure.inputs import load_inputs
from voxassure.pipeline import BatchInputs
from voxassure.runner import RunOutcome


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


# --- offline benchmarks: throughput, quality, projection ------------------------------

MEASURED = {
    "cpu_ms_per_call": 3.0,
    "day_calls_per_s": 800.0,
    "escalated_share": 0.1,
    "judge_tokens_per_call": 95.0,
    "chain_records_per_s": 250_000.0,
    "rss_base_mib": 500.0,
    "rss_mib_per_1k_calls": 30.0,
}


def test_projection_arithmetic() -> None:
    result = projection(MEASURED)
    today, tenfold = result["today"], result["tenfold"]
    assert tenfold["average_calls_per_s"] == pytest.approx(11.57, abs=0.01)  # 1M / 86400
    assert tenfold["peak_calls_per_s"] == pytest.approx(25.25, abs=0.01)  # 1M / 11 h
    assert tenfold["cores_peak"] == pytest.approx(25.25 * 0.003, abs=0.01)
    assert tenfold["cores_provisioned"] == 1
    assert tenfold["escalations_per_day"] == 100_000
    assert tenfold["judge_tokens_per_day"] == 95_000_000
    # (100k escalations + 300 sampled) x 4 min / 60 = 6,687 h; 6 h per reviewer
    assert tenfold["review_hours_per_day"] == 6687
    assert tenfold["reviewers_needed"] == 1115
    assert tenfold["hash_chain_s_per_day"] == pytest.approx(4.0, abs=0.01)
    assert tenfold["one_batch_peak_rss_gib"] == pytest.approx((500 + 30_000) / 1024, abs=0.05)
    assert today["calls_per_day"] * 10 == tenfold["calls_per_day"]
    assert today["one_batch_wall_s"] == 125
    assert result["bottlenecks"][0]["what"].startswith("human review")
    assert "Merkle" in result["bottlenecks"][-1]["remediation"]


def test_generalisation_gap_is_dev_minus_heldout() -> None:
    pooled = {"recall_caught": 0.99, "precision_fail": 0.95}
    held = {"recall_caught": 0.84, "precision_fail": None}
    summary = {
        "by_split": {
            "dev": {"exact": pooled, "fuzzy": pooled},
            "heldout": {"exact": held, "fuzzy": pooled},
        }
    }
    gap = generalisation_gap(summary)
    assert gap["exact"]["recall_caught"]["gap"] == pytest.approx(0.15)
    assert gap["exact"]["precision_fail"]["gap"] is None
    assert gap["fuzzy"]["recall_caught"]["gap"] == 0
    assert generalisation_gap({"by_split": {"dev": {}}}) == {}


def test_tree_digest_sees_names_and_bytes(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.json").write_text("1", encoding="utf-8")
    first = tree_digest(tmp_path)
    (tmp_path / "a" / "x.json").write_text("2", encoding="utf-8")
    second = tree_digest(tmp_path)
    (tmp_path / "a" / "x.json").rename(tmp_path / "a" / "y.json")
    assert len({first, second, tree_digest(tmp_path)}) == 3


def test_chain_rate_and_memory_readings() -> None:
    chained = chain_rate(2000)
    assert chained["records"] == 2000
    assert chained["records_per_s"] > 0
    rss = peak_rss_mib()
    assert rss["process"] > 10  # MiB: a unit mix-up (bytes vs KiB) would be far off
    assert rss["process"] < 64 * 1024


def test_bench_command_writes_every_result(tiny_sample: Path, tmp_path: Path) -> None:
    out = tmp_path / "results"
    args = ["bench", "--input", str(tiny_sample), "--day-calls", "40", "--day-workers", "2"]
    assert main([*args, "--workers", "1,2", "--out-dir", str(out)]) == 0
    names = {path.name for path in out.iterdir()}
    assert names == {"throughput.json", "quality.json", "assurance.json", "projection.json"}
    throughput = json.loads((out / "throughput.json").read_text(encoding="utf-8"))
    assert throughput["day"]["calls"] == 40
    assert throughput["scaling"]["outputs_identical"] is True  # I2, on the whole out/ tree
    assert [run["workers"] for run in throughput["scaling"]["runs"]] == [1, 2]
    quality = json.loads((out / "quality.json").read_text(encoding="utf-8"))
    assert quality["cascade"]["cost_recall_batch"]["all"]
    assert quality["per_rule"]
    assurance = json.loads((out / "assurance.json").read_text(encoding="utf-8"))
    assert assurance["health"] == "HEALTHY"
    for name in names:
        result = json.loads((out / name).read_text(encoding="utf-8"))
        assert result["environment"]["day_calls"] == 40


def test_borrower_partitioned_batches_give_the_same_verdicts(
    tiny_run: Path, tiny_sample: Path, tmp_path: Path
) -> None:
    """The day is audited in borrower-partitioned batches; R9 state is per borrower, so
    every verdict must equal the one-batch verdict."""
    parts = split_by_borrower(tiny_sample, 3, tmp_path)
    assert len(parts) == 3
    merged: list[str] = []
    for index, part in enumerate(parts):
        out = tmp_path / f"out_{index}"
        assert main(["run", "--input", str(part), "--out", str(out), "--no-canaries"]) == 0
        merged += (out / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    whole = (tiny_run / "verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    assert sorted(merged) == sorted(whole)


def test_day_releases_each_batch_before_the_next(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A batch's outcome holds all its calls and verdicts. If the day kept every outcome,
    the parent would hold the whole day, partitioning would bound nothing, and the peak
    memory divided by one batch would overstate memory per call."""
    outcomes: list[weakref.ref[RunOutcome]] = []

    def fake_run(*_: object) -> throughput.TimedRun:
        assert all(ref() is None for ref in outcomes), "an earlier batch is still held"
        statement = {
            "verdicts": {"PASS": 2, "FAIL": 1, "ESCALATE": 1},
            "review": {"judge_requests": 1, "judge_tokens_estimate": 90},
            "audit_log": {"records": 4},
            "health": "HEALTHY",
        }
        outcome = RunOutcome(statement, None, 0)
        outcomes.append(weakref.ref(outcome))
        return throughput.TimedRun(4, 0.5, 1.0, outcome)

    monkeypatch.setattr(throughput, "generate_day", lambda *_: None)
    monkeypatch.setattr(throughput, "split_by_borrower", lambda _f, parts, _s: [tmp_path] * parts)
    monkeypatch.setattr(throughput, "timed_run", fake_run)
    result = throughput.day(policy(), 12, workers=1, seed=1, scratch=tmp_path, batch_calls=4)
    assert result["batches"] == 3
    assert result["calls"] == 12
    assert result["verdicts"] == {"PASS": 6, "FAIL": 3, "ESCALATE": 3}
    assert result["largest_batch_calls"] == 4
    assert all(ref() is None for ref in outcomes)
