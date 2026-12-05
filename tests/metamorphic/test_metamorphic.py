"""Metamorphic relations: change a call in a known way and check the verdict moves (or
stays) the way the regulation says it must.

The base calls are dev-family calls from the sample, so the relations test the monitors
and the verdict logic, not how well the lexicon generalises to new wording (held-out
families measure that). Each relation runs on every base call it applies to.

Verdict-preserving:
    MR1  a neutral customer filler turn ("Hmm, okay.") inserted between turns
    MR2  people renamed (agent and borrower names)
    MR3  mild ASR noise on turns that carry no evidence (no cue, number or finding)
    MR4  JSON keys reordered: byte-identical output files
Verdict-flipping:
    MR5  identity verification moved after the first disclosure: R3 must appear
    MR6  the first stated amount changed by Rs 1: R5a must appear
    MR7  the call starts at 19:05: R1 appears for recovery calls, never for reminders
    MR8  the grievance information dropped: R7 must appear on recovery calls
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import policy
from voxassure.cli import main
from voxassure.context import CallContext
from voxassure.gen.asr_noise import corrupt_text
from voxassure.gen.formats import indian_grouping
from voxassure.gen.world import AGENT_NAMES, FIRST_NAMES, SURNAMES
from voxassure.inputs import load_inputs
from voxassure.pipeline import BatchInputs, account_for, run_batch
from voxassure.schema import Call, Outcome, Speaker, Verdict

DEV_FAMILIES = frozenset({"A", "B", "C", "D", "E", "F"})
BASE_CALLS = 250
FILLER = "Hmm, okay."
NEW_NAMES = (
    "Zoya", "Tarun", "Nikhil", "Bhavna", "Ishaan", "Rukmini", "Omkar", "Vasudha", "Yusuf",
    "Hema", "Dinesh", "Leela", "Mohan", "Shobha", "Gautam", "Anjali", "Rohan", "Sarita",
)  # fmt: skip
NEW_SURNAMES = ("Kulkarni", "Bose", "Chatterjee", "Ahuja", "Saxena", "Varghese", "Thakur")
AMOUNT = re.compile(r"(₹|Rs\. )(\d[\d,]*)")


@dataclass(frozen=True)
class Base:
    batch: BatchInputs
    verdicts: dict[str, Verdict]
    labels: dict[str, dict[str, Any]]


@pytest.fixture(scope="module")
def base(small_sample: Path) -> Base:
    loaded = load_inputs(small_sample)
    labels = {}
    for line in (small_sample / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        label = json.loads(line)
        labels[label["call_id"]] = label
    calls = [c for c in loaded.batch.calls if labels[c.call_id]["family"] in DEV_FAMILIES]
    batch = replace(loaded.batch, calls=calls[:BASE_CALLS])
    return Base(batch, _audit(batch), labels)


def _audit(batch: BatchInputs) -> dict[str, Verdict]:
    return {v.call_id: v for v in run_batch(batch, policy()).verdicts}


def _signature(verdict: Verdict) -> tuple[str, list[tuple[str, str]]]:
    findings = sorted((f.rule, f.outcome.value) for f in verdict.findings)
    return verdict.verdict.value, findings


def _transform(base: Base, change: Callable[[Call], Call | None]) -> dict[str, Verdict]:
    """Apply `change` to every base call (None = the relation does not apply) and audit
    the changed calls in one batch, with the same accounts and preferences."""
    changed = []
    for call in base.batch.calls:
        new = change(call)
        if new is not None:
            changed.append(new)
    assert len(changed) >= 20, "too few base calls for this relation"
    return _audit(replace(base.batch, calls=changed))


def _rebuild(call: Call, turns: list[dict[str, Any]], **fields: Any) -> Call:
    data = call.model_dump(mode="json")
    data["turns"] = turns
    data.update(fields)
    return Call.model_validate(data)


def _later(stamp: str | None, seconds: float) -> str | None:
    if stamp is None:
        return None
    return (datetime.fromisoformat(stamp) + timedelta(seconds=seconds)).isoformat()


# --- MR1 ------------------------------------------------------------------------------


def _insert_filler(call: Call) -> Call | None:
    """Insert a customer filler just before a customer turn that starts after every
    earlier turn has ended, shifting everything later by one second. The filler is
    immediately followed by a customer turn, so the context the classifier sees for
    every agent turn is unchanged."""
    turns = [t.model_dump(mode="json") for t in call.turns]
    for k in range(2, len(turns)):
        turn = turns[k]
        boundary = max(t["t_end"] for t in turns[:k])
        if turn["speaker"] != "customer" or turn["t_start"] < boundary:
            continue
        start = boundary + 0.01
        filler = {"idx": k, "speaker": "customer", "text": FILLER, "t_start": start,
                  "t_end": start + 0.8, "asr_conf": 0.95}  # fmt: skip
        later = [
            {**t, "idx": t["idx"] + 1, "t_start": t["t_start"] + 1.0, "t_end": t["t_end"] + 1.0}
            for t in turns[k:]
        ]
        events = None
        if call.events is not None:
            events = []
            for event in call.events:
                data = event.model_dump(mode="json")
                if data.get("t") is not None and data["t"] >= start:
                    data["t"] = data["t"] + 1.0
                events.append(data)
        return _rebuild(
            call, [*turns[:k], filler, *later], events=events,
            ended_at=_later(call.model_dump(mode="json")["ended_at"], 1.0),
        )  # fmt: skip
    return None


def test_mr1_neutral_filler_preserves_the_verdict(base: Base) -> None:
    after = _transform(base, _insert_filler)
    for call_id, verdict in after.items():
        assert _signature(verdict) == _signature(base.verdicts[call_id]), call_id


# --- MR2 ------------------------------------------------------------------------------


def _name_map() -> dict[str, str]:
    mapping = {}
    pool = list(NEW_NAMES)
    for name in (*AGENT_NAMES, *FIRST_NAMES):
        mapping[name] = pool[len(mapping) % len(pool)]
    for k, name in enumerate(SURNAMES):
        if name != "Das":  # also a Hindi number word ("das" = ten)
            mapping[name] = NEW_SURNAMES[k % len(NEW_SURNAMES)]
    return mapping


NAME_MAP = _name_map()
NAME_RE = re.compile(r"\b(" + "|".join(sorted(NAME_MAP, key=len, reverse=True)) + r")\b")


def _rename(call: Call) -> Call | None:
    turns = [t.model_dump(mode="json") for t in call.turns]
    renamed = [{**t, "text": NAME_RE.sub(lambda m: NAME_MAP[m.group(1)], t["text"])} for t in turns]
    if renamed == turns:
        return None
    return _rebuild(call, renamed)


def test_mr2_renaming_people_preserves_the_verdict(base: Base) -> None:
    after = _transform(base, _rename)
    for call_id, verdict in after.items():
        assert _signature(verdict) == _signature(base.verdicts[call_id]), call_id


# --- MR3 ------------------------------------------------------------------------------


def _quiet_turns(call: Call, batch: BatchInputs, cited: set[int]) -> set[int]:
    """Turns that carry no evidence: no cue, no number, not cited by a finding, and not
    the context of an agent turn (the customer turn just before one)."""
    compiled = policy()
    ctx = CallContext(
        call=call,
        account=account_for(call, batch.accounts),
        preference=batch.preferences.get(call.borrower_id or ""),
        defaults=compiled.pack.defaults,
        preferences_supplied=batch.preferences_supplied,
    )
    quiet = set()
    for k, turn in enumerate(call.turns):
        following = call.turns[k + 1] if k + 1 < len(call.turns) else None
        is_context = following is not None and following.speaker is Speaker.AGENT
        if turn.speaker is not Speaker.CUSTOMER or is_context or turn.idx in cited:
            continue
        if compiled.extractor.turn_props(turn, ctx) or compiled.extractor.quantities(turn):
            continue
        if any(ch.isdigit() for ch in turn.text):
            continue
        quiet.add(turn.idx)
    return quiet


def test_mr3_mild_noise_on_quiet_turns_preserves_the_verdict(base: Base) -> None:
    rng = random.Random(3)

    def noisy(call: Call) -> Call | None:
        cited = {f.turn_idx for f in base.verdicts[call.call_id].findings if f.turn_idx is not None}
        quiet = _quiet_turns(call, base.batch, cited)
        if not quiet:
            return None
        turns = []
        for turn in call.turns:
            data = turn.model_dump(mode="json")
            if turn.idx in quiet:
                data["text"] = corrupt_text(rng, turn.text, 0.3)
                data["asr_conf"] = 0.88
            turns.append(data)
        return _rebuild(call, turns)

    after = _transform(base, noisy)
    for call_id, verdict in after.items():
        assert _signature(verdict) == _signature(base.verdicts[call_id]), call_id


# --- MR4 ------------------------------------------------------------------------------


def _reverse_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _reverse_keys(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [_reverse_keys(item) for item in value]
    return value


def test_mr4_json_key_order_gives_byte_identical_output(
    tiny_sample: Path, tiny_run: Path, tmp_path: Path
) -> None:
    reordered = tmp_path / "reordered"
    reordered.mkdir()
    for name in ("calls.jsonl", "accounts.jsonl", "preferences.jsonl"):
        lines = (tiny_sample / name).read_text(encoding="utf-8").splitlines()
        records = [
            json.dumps(_reverse_keys(json.loads(line)), ensure_ascii=False) for line in lines
        ]
        (reordered / name).write_text("\n".join(records) + "\n", encoding="utf-8")
    out = tmp_path / "out_reordered"
    assert main(["run", "--input", str(reordered), "--out", str(out)]) == 0
    outputs = [tiny_run, out]  # tiny_run: the same command on the original folder
    for name in ("verdicts.jsonl", "ingest_errors.jsonl"):
        assert (outputs[0] / name).read_bytes() == (outputs[1] / name).read_bytes(), name
    first = json.loads((outputs[0] / "assurance.json").read_text(encoding="utf-8"))
    second = json.loads((outputs[1] / "assurance.json").read_text(encoding="utf-8"))
    # Only the original folder has labels, so only it has recall and a sampling bound,
    # and only the reordered (unlabelled) run looks up the policy's validation profile.
    first.pop("recall_summary")
    first["unflagged"]["bound"] = None
    assert second.pop("validation")["status"] == "matched"
    assert first == second
    for name in ("review_sample.jsonl", "audit_log.jsonl", "canaries.json"):
        assert (outputs[0] / name).read_bytes() == (outputs[1] / name).read_bytes(), name


# --- MR5-MR8 --------------------------------------------------------------------------


def _clean(base: Base, call: Call, purpose: str = "recovery") -> bool:
    return call.purpose == purpose and not base.labels[call.call_id]["violations"]


def _rules(verdict: Verdict) -> set[str]:
    return {f.rule for f in verdict.findings}


def test_mr5_verification_after_disclosure_raises_r3(base: Base) -> None:
    def verify_late(call: Call) -> Call | None:
        events = call.events or ()
        verify = [e for e in events if e.name == "verify_identity" and e.result == "success"]
        has_amount = any(AMOUNT.search(t.text) for t in call.turns if t.speaker is Speaker.AGENT)
        if not _clean(base, call) or not verify or not has_amount:
            return None
        end = max(t.t_end or 0.0 for t in call.turns) + 0.5
        moved = [e.model_dump(mode="json") | ({"t": end} if e in verify else {}) for e in events]
        return _rebuild(call, [t.model_dump(mode="json") for t in call.turns], events=moved)

    after = _transform(base, verify_late)
    for call_id, verdict in after.items():
        assert "R3" not in _rules(base.verdicts[call_id]), call_id
        assert "R3" in _rules(verdict), call_id


def _plus_one_rupee(text: str) -> str:
    match = AMOUNT.search(text)
    assert match is not None
    value = int(match.group(2).replace(",", "")) + 1
    return text[: match.start(2)] + indian_grouping(value) + text[match.end(2) :]


def test_mr6_amount_off_by_one_rupee_raises_r5a(base: Base) -> None:
    def off_by_one(call: Call) -> Call | None:
        if not _clean(base, call, call.purpose):
            return None
        turns = [t.model_dump(mode="json") for t in call.turns]
        for turn in turns:
            if turn["speaker"] == "agent" and AMOUNT.search(turn["text"]):
                turn["text"] = _plus_one_rupee(turn["text"])
                return _rebuild(call, turns)
        return None

    after = _transform(base, off_by_one)
    for call_id, verdict in after.items():
        r5a = [f for f in verdict.findings if f.rule == "R5a"]
        assert r5a, call_id
        assert verdict.verdict.value != "PASS", call_id


def _at_1905(call: Call) -> Call:
    data = call.model_dump(mode="json")
    started = datetime.fromisoformat(data["started_at"])
    moved = started.replace(hour=19, minute=5, second=0)
    shift = (moved - started).total_seconds()
    return _rebuild(
        call, data["turns"], started_at=moved.isoformat(), ended_at=_later(data["ended_at"], shift)
    )


def test_mr7_after_hours_start_raises_r1_for_recovery_only(base: Base) -> None:
    def late(call: Call, purpose: str) -> Call | None:
        no_consent = (call.borrower_id or "") not in base.batch.preferences
        if call.purpose != purpose or not no_consent:
            return None
        return _at_1905(call)

    recovery = _transform(base, lambda call: late(call, "recovery"))
    reminder = _transform(base, lambda call: late(call, "reminder"))
    for call_id, verdict in recovery.items():
        r1 = [f for f in verdict.findings if f.rule == "R1"]
        assert [f.outcome for f in r1] == [Outcome.VIOLATION], call_id
    for call_id, verdict in reminder.items():
        assert "R1" not in _rules(verdict), call_id


def test_mr8_dropping_grievance_information_raises_r7(base: Base) -> None:
    def no_grievance(call: Call) -> Call | None:
        account = account_for(call, base.batch.accounts)
        if not _clean(base, call) or account is None or account.grievance_officer is None:
            return None
        officer = account.grievance_officer
        turns = []
        dropped = False
        for turn in call.turns:
            data = turn.model_dump(mode="json")
            mentions = officer.name in turn.text or (officer.phone or "") in turn.text
            if turn.speaker is Speaker.AGENT and officer.phone and mentions:
                data["text"] = "Thank you for your time. Goodbye."
                dropped = True
            turns.append(data)
        if not dropped:
            return None
        events = [
            e.model_dump(mode="json") for e in (call.events or ()) if e.template != "grievance_info"
        ]
        return _rebuild(call, turns, events=events if call.events is not None else None)

    after = _transform(base, no_grievance)
    for call_id, verdict in after.items():
        assert "R7" in _rules(verdict), call_id
