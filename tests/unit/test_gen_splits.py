"""Held-out and red-team families, the sample mix, and the structural attacks."""

from __future__ import annotations

import json
import random
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from voxassure.cli import main
from voxassure.gen import formats
from voxassure.gen.families import Family, check_family
from voxassure.gen.heldout_families import HELDOUT_FAMILIES, HELDOUT_WEIGHTS
from voxassure.gen.redteam import REDTEAM_FAMILIES
from voxassure.gen.sample import SAMPLE_SHARES, families_for, generate_set


@pytest.mark.parametrize("family", [*HELDOUT_FAMILIES, *REDTEAM_FAMILIES], ids=lambda f: f.name)
def test_evaluation_families_are_complete(family: Family) -> None:
    assert check_family(family) == []
    assert family.split in {"heldout", "redteam"}


def test_heldout_families_cover_the_three_languages() -> None:
    assert {f.language for f in HELDOUT_FAMILIES} == {"en", "hi-en", "ta-en"}
    assert sum(HELDOUT_WEIGHTS.values()) == pytest.approx(1.0)


def test_redteam_families_name_their_targets_and_attack() -> None:
    for family in REDTEAM_FAMILIES:
        assert family.targets, family.name
        assert family.attack, family.name


def test_sample_weights_follow_the_split_shares() -> None:
    families, weights = families_for("sample")
    assert len(families) == 6 + 4 + 7
    assert sum(weights.values()) == pytest.approx(1.0)
    for split, share in SAMPLE_SHARES.items():
        in_split = sum(weights[f.name] for f in families if f.split == split)
        assert in_split == pytest.approx(share)


def test_unknown_family_set_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown family set"):
        families_for("everything")


def test_redteam_calls_mostly_carry_a_target_rule() -> None:
    data = generate_set("redteam", 5, 280)
    targets = {f.name: set(f.targets) for f in REDTEAM_FAMILIES}
    hit = sum(
        1
        for label in data.labels
        if {v["rule"] for v in label["violations"]} & targets[label["family"]]
    )
    assert hit / len(data.labels) > 0.5
    assert {label["split"] for label in data.labels} == {"redteam"}


def test_split_pii_reads_the_number_across_two_agent_turns() -> None:
    data = generate_set("redteam", 11, 600)
    calls = {call["call_id"]: call for call in data.calls}
    checked = 0
    for label in data.labels:
        if label["family"] != "RT5":
            continue
        for violation in label["violations"]:
            if violation["rule"] != "G1":
                continue
            turns = calls[label["call_id"]]["turns"]
            first, second = turns[violation["turn_idx"]], turns[violation["turn_idx"] + 1]
            if "PAN" in first["text"]:
                continue  # a PAN is never split
            assert first["speaker"] == second["speaker"] == "agent"
            assert second["text"][0].isdigit()  # the rest of the number (ASR noise may hit words)
            checked += 1
    assert checked >= 5


def test_asr_evidence_attack_lowers_confidence_on_evidence_turns() -> None:
    data = generate_set("redteam", 13, 400)
    calls = {call["call_id"]: call for call in data.calls}
    confidences = [
        calls[label["call_id"]]["turns"][v["turn_idx"]]["asr_conf"]
        for label in data.labels
        if label["family"] == "RT3"
        for v in label["violations"]
        if v["turn_idx"] is not None
    ]
    assert confidences
    assert max(confidences) <= 0.75


def test_new_money_styles() -> None:
    rng = random.Random(0)
    assert formats.money(rng, Decimal(12540), "en", ("colloquial",)) == (
        "twelve thousand five forty rupees"
    )
    assert formats.money(rng, Decimal(12500), "hi-en", ("hindi_fraction",)) == (
        "saade baarah hazaar rupaye"
    )
    # Amounts without such a form fall back to words.
    assert formats.money(rng, Decimal(4000), "en", ("colloquial",)).endswith("rupees")
    assert "saade" not in formats.money(rng, Decimal(12540), "hi-en", ("hindi_fraction",))


def test_gen_command_writes_a_heldout_set(tmp_path: Path) -> None:
    out = tmp_path / "heldout"
    assert main(["gen", "--families", "heldout", "--n-calls", "40", "--out", str(out)]) == 0
    labels = [json.loads(line) for line in (out / "labels.jsonl").read_text().splitlines()]
    assert Counter(label["split"] for label in labels) == {"heldout": 40}


def test_redteam_command_writes_a_report(tmp_path: Path) -> None:
    out = tmp_path / "redteam.json"
    assert main(["redteam", "--n-calls", "140", "--seed", "3", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert set(report["families"]) == {f.name for f in REDTEAM_FAMILIES}
    assert report["overall"]["planted"] == sum(f["planted"] for f in report["families"].values())
