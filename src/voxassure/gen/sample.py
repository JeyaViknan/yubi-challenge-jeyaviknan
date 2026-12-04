"""Named data sets: which template families a generated set uses, and how often.

    dev      families A-F (what the lexicon and the classifier were built from)
    heldout  families G-J (written separately, used only to evaluate)
    redteam  families RT1-RT7 (attacks, used only to evaluate)
    sample   the committed sample: about 60% dev, 25% held-out and 15% red-team calls

This is the only module that brings the held-out and red-team families together with the
generator, and only the `gen` and `redteam` commands import it, inside the command. The
auditor and the classifier's training code never import it (invariant I11).
"""

from __future__ import annotations

from voxassure.gen.dev_families import DEV_FAMILIES, DEV_WEIGHTS
from voxassure.gen.families import Family
from voxassure.gen.generate import Dataset, generate
from voxassure.gen.heldout_families import HELDOUT_FAMILIES, HELDOUT_WEIGHTS
from voxassure.gen.redteam import REDTEAM_FAMILIES, REDTEAM_WEIGHTS

SETS = ("dev", "heldout", "redteam", "sample")
SAMPLE_SHARES = {"dev": 0.60, "heldout": 0.25, "redteam": 0.15}


def _split(name: str) -> tuple[tuple[Family, ...], dict[str, float]]:
    if name == "dev":
        return DEV_FAMILIES, DEV_WEIGHTS
    if name == "heldout":
        return HELDOUT_FAMILIES, HELDOUT_WEIGHTS
    if name == "redteam":
        return REDTEAM_FAMILIES, REDTEAM_WEIGHTS
    raise ValueError(f"unknown family set {name!r}; expected one of {', '.join(SETS)}")


def families_for(name: str) -> tuple[tuple[Family, ...], dict[str, float]]:
    """The families of a named set and their weights (a family's share of borrowers)."""
    if name != "sample":
        return _split(name)
    families: list[Family] = []
    weights: dict[str, float] = {}
    for split, share in SAMPLE_SHARES.items():
        members, member_weights = _split(split)
        total = sum(member_weights.values())
        families.extend(members)
        for family in members:
            weights[family.name] = share * member_weights[family.name] / total
    return tuple(families), weights


def generate_set(name: str, seed: int, n_calls: int) -> Dataset:
    families, weights = families_for(name)
    return generate(seed, n_calls, families=families, weights=weights)
