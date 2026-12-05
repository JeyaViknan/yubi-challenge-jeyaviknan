"""Validation profile: used only for the exact policy it was measured under."""

from __future__ import annotations

import json
from pathlib import Path

from tests.helpers import ROOT, policy
from voxassure.assurance.validation import (
    INVALID,
    KIND,
    MATCHED,
    MISSING,
    STALE,
    build_profile,
    load_profile,
    profile_path,
)

PACK = ROOT / "policies/rbi_recovery_2027.yaml"


def _profile(tiny_run: Path) -> dict:
    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    metrics = json.loads((tiny_run / "metrics.json").read_text(encoding="utf-8"))
    return build_profile(statement, metrics, "tiny")


def test_profile_sits_next_to_its_pack() -> None:
    assert profile_path(PACK) == ROOT / "policies/rbi_recovery_2027.validation.json"


def test_built_profile_carries_the_labelled_measurements(tiny_run: Path) -> None:
    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    metrics = json.loads((tiny_run / "metrics.json").read_text(encoding="utf-8"))
    profile = _profile(tiny_run)
    assert profile["kind"] == KIND
    assert profile["policy_hash"] == statement["policy"]["hash"]
    assert profile["rules"] == metrics["rules"]
    assert profile["recall_summary"] == statement["recall_summary"]
    assert profile["data"]["calls"] == metrics["calls_scored"]
    assert set(profile["data"]["calls_by_split"]) <= {"dev", "heldout", "redteam"}


def test_profile_is_used_only_under_the_same_policy(tiny_run: Path, tmp_path: Path) -> None:
    profile = _profile(tiny_run)
    path = tmp_path / "p.validation.json"
    path.write_text(json.dumps(profile), encoding="utf-8")

    matched = load_profile(path, profile["policy_hash"])
    assert matched.status == MATCHED
    assert matched.profile == profile
    assert matched.summary()["calls"] == profile["data"]["calls"]

    stale = load_profile(path, "sha256:" + "0" * 64)
    assert stale.status == STALE
    assert stale.profile is None
    assert stale.summary() == {
        "status": STALE,
        "path": path.as_posix(),
        "policy_hash": profile["policy_hash"],
    }


def test_missing_and_malformed_profiles_are_not_used(tmp_path: Path) -> None:
    assert load_profile(tmp_path / "none.json", "sha256:x").status == MISSING
    broken = tmp_path / "broken.json"
    for text in ("{not json", "[]", json.dumps({"kind": "something-else"}),
                 json.dumps({"kind": KIND, "policy_hash": "sha256:x"})):  # fmt: skip
        broken.write_text(text, encoding="utf-8")
        check = load_profile(broken, "sha256:x")
        assert check.status == INVALID, text
        assert check.profile is None


def test_committed_profile_matches_the_shipped_policy() -> None:
    """Changing the pack, the lexicon or the classifier changes the policy hash; the
    committed profile must then be regenerated with `make validation`."""
    check = load_profile(profile_path(PACK), policy().policy_hash)
    assert check.status == MATCHED, "policy changed: run `make validation` and commit the profile"
