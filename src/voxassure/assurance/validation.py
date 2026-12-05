"""Validation profile: what this exact policy caught when it was validated on labelled calls.

A run on data without labels cannot measure recall. The profile carries the labelled
measurements of the same compiled policy, so the report can still show how far each
detector can be trusted, always marked as validation results and never as this batch's.

The policy hash covers the pack, the lexicon and the trained cascade, so any change to
the rules, the cue words or the classifier changes it. A profile whose hash differs from
the running policy is reported as stale and its numbers are not used.

    voxassure validate --input data/sample        # writes policies/<pack>.validation.json
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

KIND = "argus-validation-profile"
MATCHED, STALE, MISSING, INVALID = "matched", "stale", "missing", "invalid"


def profile_path(pack: Path) -> Path:
    """The profile that belongs to a pack sits next to it: <pack>.validation.json."""
    return pack.with_name(f"{pack.stem}.validation.json")


def build_profile(
    statement: dict[str, Any], metrics: dict[str, Any], source: str
) -> dict[str, Any]:
    """The profile of a labelled run: its per-rule scores and pooled catch rates, stamped
    with the policy hash they were measured under."""
    calls_by_split: Counter[str] = Counter()
    for family in metrics["by_family"].values():
        calls_by_split[family["split"]] += family["calls"]
    return {
        "kind": KIND,
        "policy_hash": statement["policy"]["hash"],
        "pack": {"pack": statement["policy"]["pack"], "version": statement["policy"]["version"]},
        "auditor_version": statement["auditor_version"],
        "data": {
            "source": source,
            "calls": metrics["calls_scored"],
            "calls_by_split": dict(sorted(calls_by_split.items())),
        },
        "rules": metrics["rules"],
        "unevaluated_rules": metrics["unevaluated_rules"],
        "recall_summary": statement["recall_summary"],
    }


@dataclass(frozen=True)
class ProfileCheck:
    status: str  # matched | stale | missing | invalid
    path: str
    profile: dict[str, Any] | None = None  # set only when matched
    found_hash: str | None = None  # the profile's policy hash, when it could be read

    def summary(self) -> dict[str, Any]:
        """What the assurance statement records about the profile."""
        out: dict[str, Any] = {"status": self.status, "path": self.path}
        if self.found_hash is not None:
            out["policy_hash"] = self.found_hash
        if self.profile is not None:
            out["calls"] = self.profile["data"]["calls"]
            out["source"] = self.profile["data"]["source"]
        return out


def load_profile(path: Path, policy_hash: str) -> ProfileCheck:
    """Read a profile and use it only if it was measured under this exact policy."""
    shown = path.as_posix()
    if not path.exists():
        return ProfileCheck(MISSING, shown)
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ProfileCheck(INVALID, shown)
    needed = ("policy_hash", "data", "rules", "recall_summary")
    if (
        not isinstance(profile, dict)
        or profile.get("kind") != KIND
        or any(key not in profile for key in needed)
    ):
        return ProfileCheck(INVALID, shown)
    found = str(profile["policy_hash"])
    if found != policy_hash:
        return ProfileCheck(STALE, shown, found_hash=found)
    return ProfileCheck(MATCHED, shown, profile, found)
