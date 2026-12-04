"""I2 - same inputs, pack and seed give byte-identical outputs across runs."""

from pathlib import Path

import pytest

from tests.helpers import ROOT
from voxassure.canonical import hash_file
from voxassure.cli import main


def _tree(out: Path) -> dict[str, str]:
    return {str(p.relative_to(out)): hash_file(p) for p in sorted(out.rglob("*")) if p.is_file()}


def _run(source: Path, out: Path, workers: int = 1) -> dict[str, str]:
    assert main(["run", "--input", str(source), "--out", str(out), "--workers", str(workers)]) == 0
    return _tree(out)


def test_inv_i02_two_runs_are_byte_identical(
    tiny_sample: Path, tiny_run: Path, tmp_path: Path
) -> None:
    first = _tree(tiny_run)
    assert _run(tiny_sample, tmp_path / "again") == first
    assert {"verdicts.jsonl", "audit_log.jsonl", "canaries.json"} <= set(first)
    assert any(name.startswith("incidents/") for name in first)


def test_inv_i02_worker_count_does_not_change_any_output(
    tiny_sample: Path, tiny_run: Path, tmp_path: Path
) -> None:
    """Calls are partitioned by borrower (so R9 windows stay whole) and merged back in
    input order: 2 and 4 workers write the same bytes as 1."""
    one = _tree(tiny_run)
    assert _run(tiny_sample, tmp_path / "two", workers=2) == one
    assert _run(tiny_sample, tmp_path / "four", workers=4) == one


@pytest.mark.slow
def test_inv_i02_two_runs_on_the_full_sample_are_byte_identical(tmp_path: Path) -> None:
    sample = ROOT / "data" / "sample"
    assert _run(sample, tmp_path / "a") == _run(sample, tmp_path / "b")
