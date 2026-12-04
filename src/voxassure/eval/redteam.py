"""Red-team evaluation: generate the attack families, audit them, count what slips through.

Evaluation only. The auditor never imports this module (invariant I11); the `redteam`
command imports it inside the command. For each family the report counts its target
rules only (the rules the family attacks), so an evasion is "a planted target violation
with no finding at all, neither FAIL nor ESCALATE". Calls with a planted violation that
got PASS are counted too: a rule can be evaded while another rule still fails the call.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from voxassure import __version__
from voxassure.eval.metrics import FamilyTally
from voxassure.gen.redteam import REDTEAM_FAMILIES
from voxassure.gen.sample import generate_set
from voxassure.inputs import load_inputs
from voxassure.pipeline import run_batch
from voxassure.policy.compiler import CompiledPolicy
from voxassure.schema import Outcome, Verdict

REDTEAM_SEED = 6122026
REDTEAM_CALLS = 1400  # about 200 calls per family


def redteam_report(
    policy: CompiledPolicy,
    seed: int = REDTEAM_SEED,
    n_calls: int = REDTEAM_CALLS,
    workers: int = 1,
) -> dict[str, Any]:
    """The report does not depend on `workers` (the batch output is the same, I2)."""
    dataset = generate_set("redteam", seed, n_calls)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        dataset.write(folder)
        (folder / "labels.jsonl").unlink()  # the auditor runs without labels
        verdicts = run_batch(load_inputs(folder).batch, policy, workers=workers).verdicts
    labels = {label["call_id"]: label for label in dataset.labels}
    tallies = _tally(verdicts, labels)
    families: dict[str, Any] = {}
    for family in REDTEAM_FAMILIES:
        summary = tallies[family.name].summary(only=set(family.targets))
        summary["targets"] = list(family.targets)
        summary["attack"] = family.attack
        families[family.name] = summary
    planted = sum(f["planted"] for f in families.values())
    evaded = sum(f["evaded"] for f in families.values())
    return {
        "auditor_version": __version__,
        "policy_hash": policy.policy_hash,
        "seed": seed,
        "calls": n_calls,
        "definition": "evaded = planted target-rule violation with no finding (no FAIL, "
        "no ESCALATE); counts are per (call, rule)",
        "overall": {
            "planted": planted,
            "evaded": evaded,
            "evasion_rate": round(evaded / planted, 4) if planted else None,
        },
        "families": families,
    }


def _tally(verdicts: list[Verdict], labels: dict[str, dict[str, Any]]) -> dict[str, FamilyTally]:
    tallies: dict[str, FamilyTally] = {}
    for verdict in verdicts:
        label = labels[verdict.call_id]
        tally = tallies.setdefault(label["family"], FamilyTally(label["split"]))
        truth = {violation["rule"] for violation in label["violations"]}
        tally.calls += 1
        if truth:
            tally.violating_calls += 1
            tally.violating_calls_passed += int(verdict.verdict.value == "PASS")
        for rule in sorted(truth & set(verdict.rules_evaluated)):
            findings = [f for f in verdict.findings if f.rule == rule]
            violated = any(f.outcome is Outcome.VIOLATION for f in findings)
            tally.add(rule, violated, bool(findings))
    return tallies
