import json
from pathlib import Path

import pytest
from hypothesis import settings

from tests.helpers import ROOT

# Derandomised so the default suite is reproducible run to run (and in CI).
settings.register_profile("default", derandomize=True, deadline=None, max_examples=60)
settings.load_profile("default")

SMALL_SAMPLE_CALLS = 400
TINY_SAMPLE_CALLS = 150


@pytest.fixture(scope="session")
def small_sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The first calls of data/sample with their accounts, preferences and labels, so
    end-to-end tests stay fast. The full sample runs in `make run` and the slow tests."""
    return _first_calls(tmp_path_factory.mktemp("small_sample"), SMALL_SAMPLE_CALLS)


@pytest.fixture(scope="session")
def tiny_sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Fewer calls still, for tests that run the whole CLI several times."""
    return _first_calls(tmp_path_factory.mktemp("tiny_sample"), TINY_SAMPLE_CALLS)


def _first_calls(target: Path, n_calls: int) -> Path:
    source = ROOT / "data" / "sample"
    lines = (source / "calls.jsonl").read_text(encoding="utf-8").splitlines()[:n_calls]
    calls = [json.loads(line) for line in lines]
    ids = {call["call_id"] for call in calls}
    (target / "calls.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    labels = [
        line
        for line in (source / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if json.loads(line)["call_id"] in ids
    ]
    (target / "labels.jsonl").write_text("\n".join(labels) + "\n", encoding="utf-8")
    for name in ("accounts.jsonl", "preferences.jsonl"):
        (target / name).write_bytes((source / name).read_bytes())
    return target


@pytest.fixture(scope="session")
def tiny_run(tiny_sample: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """`voxassure run` on the tiny sample (canaries on, one worker): its out/ folder.
    Read-only: tests that change a file copy it first."""
    from voxassure.cli import main

    out = tmp_path_factory.mktemp("tiny_run")
    assert main(["run", "--input", str(tiny_sample), "--out", str(out)]) == 0
    return out
