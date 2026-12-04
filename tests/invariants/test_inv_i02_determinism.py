"""I2 - same inputs, pack and seed give byte-identical outputs across runs."""

from pathlib import Path

from voxassure.canonical import hash_file
from voxassure.cli import main


def _run(out: Path) -> dict[str, str]:
    assert main(["run", "--input", "data/sample", "--out", str(out)]) == 0
    return {p.name: hash_file(p) for p in sorted(out.iterdir()) if p.is_file()}


def test_inv_i02_two_runs_are_byte_identical(tmp_path: Path) -> None:
    first = _run(tmp_path / "a")
    second = _run(tmp_path / "b")
    assert first == second
    assert "verdicts.jsonl" in first
