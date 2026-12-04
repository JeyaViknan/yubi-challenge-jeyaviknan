"""I2 - same inputs, pack and seed give byte-identical outputs across runs."""

from pathlib import Path

import pytest

from tests.helpers import ROOT
from voxassure.canonical import hash_file
from voxassure.cli import main


def _run(source: Path, out: Path) -> dict[str, str]:
    assert main(["run", "--input", str(source), "--out", str(out)]) == 0
    return {p.name: hash_file(p) for p in sorted(out.iterdir()) if p.is_file()}


def test_inv_i02_two_runs_are_byte_identical(small_sample: Path, tmp_path: Path) -> None:
    first = _run(small_sample, tmp_path / "a")
    second = _run(small_sample, tmp_path / "b")
    assert first == second
    assert "verdicts.jsonl" in first


@pytest.mark.slow
def test_inv_i02_two_runs_on_the_full_sample_are_byte_identical(tmp_path: Path) -> None:
    sample = ROOT / "data" / "sample"
    assert _run(sample, tmp_path / "a") == _run(sample, tmp_path / "b")
