import json
from pathlib import Path

import pytest
from hypothesis import settings

from tests.helpers import ROOT

# Derandomised so the default suite is reproducible run to run (and in CI).
settings.register_profile("default", derandomize=True, deadline=None, max_examples=60)
settings.load_profile("default")

SMALL_SAMPLE_CALLS = 400


@pytest.fixture(scope="session")
def small_sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The first calls of data/sample with their accounts, preferences and labels, so
    end-to-end tests stay fast. The full sample runs in `make run` and the slow tests."""
    source = ROOT / "data" / "sample"
    target = tmp_path_factory.mktemp("small_sample")
    lines = (source / "calls.jsonl").read_text(encoding="utf-8").splitlines()[:SMALL_SAMPLE_CALLS]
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
