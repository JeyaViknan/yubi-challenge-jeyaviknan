"""I12 - canary isolation: canaries never reach business outputs or counts, and the
auditor cannot see the registry.

Static: the auditor's import closure contains neither canary module nor the runner that
holds the registry. Runtime: canary calls look like the batch's own calls, no canary
identifier appears in any output file, and every business output is byte-identical
with and without canaries.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tests.imports import AUDITOR_ENTRY_POINTS, import_closure
from voxassure.assurance.canaries import DEMO_SALT, make_canaries
from voxassure.canonical import canonical_json
from voxassure.cli import main
from voxassure.inputs import load_inputs
from voxassure.statement import render

CANARY_SIDE = {"voxassure.assurance.canaries", "voxassure.gen.canaries", "voxassure.runner"}
# Outputs that may differ with canaries on: the canary check itself and what reports it.
CANARY_OUTPUTS = {"canaries.json", "assurance.json", "audit_log.jsonl", "report.html"}


def _files(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_inv_i12_the_auditor_never_imports_the_canary_side() -> None:
    closure = import_closure(AUDITOR_ENTRY_POINTS)
    assert "voxassure.pipeline" in closure
    assert closure & CANARY_SIDE == set()


def test_inv_i12_canaries_look_like_the_batch_calls(tiny_sample: Path) -> None:
    batch = load_inputs(tiny_sample).batch
    canaries, registry = make_canaries(batch, DEMO_SALT)
    business_ids = {call.call_id for call in batch.calls}
    for call in canaries.calls:
        assert re.fullmatch(r"c_\d{6}", call.call_id), call.call_id
        assert call.call_id not in business_ids
        assert "canary" not in canonical_json(call.model_dump(mode="json")).lower()
    assert not any(registry.is_canary(call_id) for call_id in business_ids)
    # The registry is keyed by salted hashes, never by call id.
    assert not set(registry.expected) & {call.call_id for call in canaries.calls}


def test_inv_i12_no_canary_identifier_in_any_output(tiny_sample: Path, tiny_run: Path) -> None:
    canaries, _ = make_canaries(load_inputs(tiny_sample).batch, DEMO_SALT)
    identifiers = {call.call_id for call in canaries.calls}
    identifiers |= {call.borrower_id for call in canaries.calls if call.borrower_id}
    identifiers |= set(canaries.accounts)
    for name, content in _files(tiny_run).items():
        text = content.decode("utf-8")
        leaked = sorted(i for i in identifiers if f'"{i}"' in text or i in name)
        assert leaked == [], name


def test_inv_i12_business_outputs_are_identical_without_canaries(
    tiny_sample: Path, tiny_run: Path, tmp_path: Path
) -> None:
    plain = tmp_path / "plain"
    assert main(["run", "--input", str(tiny_sample), "--out", str(plain), "--no-canaries"]) == 0
    with_canaries, without = _files(tiny_run), _files(plain)
    assert "canaries.json" in with_canaries
    assert "canaries.json" not in without
    for name in sorted(set(with_canaries) - CANARY_OUTPUTS):
        assert with_canaries[name] == without.get(name), name

    first = json.loads(with_canaries["assurance.json"])
    second = json.loads(without["assurance.json"])
    calls = len((tiny_sample / "calls.jsonl").read_text(encoding="utf-8").splitlines())
    assert first["calls_audited"] == second["calls_audited"] == calls
    assert sum(first["verdicts"].values()) == calls
    assert first["canaries"]["injected"] == first["canaries"]["audited"] == 18
    assert (first["health"], second["health"], second["canaries"]) == ("HEALTHY", "UNKNOWN", None)
    for key in ("canaries", "health", "audit_log"):
        first.pop(key), second.pop(key)
    assert first == second
    lines = render(json.loads(without["assurance.json"]), None)
    assert "Canaries:           not injected (--no-canaries) → AUDITOR UNKNOWN" in lines
