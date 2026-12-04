"""The committed sample is exactly what `make data` produces."""

from pathlib import Path

from tests.helpers import ROOT
from voxassure.gen.sample import generate_set

SAMPLE = ROOT / "data" / "sample"
SEED = 20261204  # keep in step with the Makefile's `data` target
N_CALLS = 3000


def test_sample_regenerates_byte_identically(tmp_path: Path) -> None:
    generate_set("sample", SEED, N_CALLS).write(tmp_path)
    for name in ("calls.jsonl", "accounts.jsonl", "preferences.jsonl", "labels.jsonl"):
        assert (tmp_path / name).read_bytes() == (SAMPLE / name).read_bytes(), name


def test_makefile_uses_the_same_arguments() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert f"--seed {SEED} --n-calls {N_CALLS}" in makefile
    assert "--families sample" in makefile
