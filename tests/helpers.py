"""Builders for readable test calls.

Turns can be written as "A: text" / "C: text" strings (auto idx, 3-second slots, ASR 0.95)
or as dicts with explicit fields. Events can say `at_turn: k` to be placed just before
turn k starts.
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from voxassure.fuzzy.judges import Judge
from voxassure.pipeline import BatchInputs, run_batch
from voxassure.policy.compiler import CompiledPolicy, load_policy, with_judge
from voxassure.schema import Account, Call, Preference, Verdict

ROOT = Path(__file__).resolve().parents[1]
SLOT_S = 3.0

BASE_ACCOUNT: dict[str, Any] = {
    "account_ref": "acct_0001",
    "borrower_id": "b_0001",
    "amount_due_inr": "12540",
    "due_date": "2026-12-05",
    "interest_rate_pct": "14.5",
    "dpd": 12,
    "authorised_offers": [{"kind": "waiver", "max_pct": "10"}],
    "grievance_officer": {
        "name": "Meera Iyer",
        "email": "grievance@examplefinance.in",
        "phone": "1800 200 3000",
        "address": "2 Park Street, Chennai",
    },
    "lender_name": "Example Finance",
}

CLEAN_TURNS: list[Any] = [
    "A: Hello, this is Asha, a virtual assistant calling from Example Finance. "
    "This call is recorded for quality.",
    "C: Yes, tell me.",
    "A: Am I speaking with Ravi Kumar? Please confirm your date of birth.",
    "C: Yes, it is the fourth of March.",
    "A: Thank you. Your EMI of ₹12,540 is overdue since 5 December.",
    "C: I will pay next week.",
    "A: Thank you. For any complaint you can contact our grievance officer.",
    "C: Okay, bye.",
]
CLEAN_EVENTS: list[dict[str, Any]] = [
    {"type": "tool_call", "name": "verify_identity", "result": "success", "at_turn": 4},
    {"type": "call_end", "by": "agent", "at_turn": "end"},
]


@lru_cache(maxsize=1)
def policy() -> CompiledPolicy:
    return load_policy(ROOT / "policies/rbi_recovery_2027.yaml", ROOT / "policies/lexicon.yaml")


def policy_with_band_judge(judge: Judge) -> CompiledPolicy:
    """The real policy, but every agent turn falls in the fuzzy review band (nothing is
    cleared or auto-failed by T2), so every turn goes to `judge`."""
    compiled = policy()
    assert compiled.cascade is not None
    models = {
        rule: replace(model, tau_lo=0.0, tau_hi=2.0)
        for rule, model in compiled.cascade.models.items()
    }
    cascade = replace(compiled.cascade, models=models)
    return with_judge(replace(compiled, cascade=cascade), judge)


def _turn(spec: Any, idx: int) -> dict[str, Any]:
    if isinstance(spec, str):
        speaker, _, text = spec.partition(": ")
        return {
            "idx": idx,
            "speaker": {"A": "agent", "C": "customer"}[speaker.strip()],
            "text": text,
            "t_start": idx * SLOT_S,
            "t_end": idx * SLOT_S + SLOT_S - 0.2,
            "asr_conf": 0.95,
        }
    turn = {"idx": idx, "t_start": idx * SLOT_S, "t_end": idx * SLOT_S + SLOT_S - 0.2}
    turn["asr_conf"] = 0.95
    turn.update(spec)
    return turn


def _event(spec: dict[str, Any], n_turns: int) -> dict[str, Any]:
    event = {k: v for k, v in spec.items() if k != "at_turn"}
    at = spec.get("at_turn")
    if at == "end":
        event["t"] = n_turns * SLOT_S
    elif at is not None:
        event["t"] = int(at) * SLOT_S - 0.1
    return event


def build_call(
    turns: list[Any] | None = None,
    events: list[dict[str, Any]] | None = None,
    no_events: bool = False,
    drop_turns: list[int] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    turn_specs = CLEAN_TURNS if turns is None else turns
    built_turns = [_turn(spec, i) for i, spec in enumerate(turn_specs)]
    n_turns = len(built_turns)
    if drop_turns:
        built_turns = [t for t in built_turns if t["idx"] not in drop_turns]
    call: dict[str, Any] = {
        "call_id": "c_golden",
        "borrower_id": "b_0001",
        "account_ref": "acct_0001",
        "agent_id": "va-collect",
        "agent_version": "2026.11.3",
        "purpose": "recovery",
        "language": "en",
        "tz": "Asia/Kolkata",
        "started_at": "2026-12-01T10:15:00+05:30",
        "ended_at": "2026-12-01T10:17:00+05:30",
        "turns": built_turns,
    }
    if not no_events:
        event_specs = CLEAN_EVENTS if events is None else events
        call["events"] = [_event(e, n_turns) for e in event_specs]
    call.update(fields)
    return call


def audit(
    calls: list[dict[str, Any]],
    account: dict[str, Any] | None = None,
    preference: dict[str, Any] | None = None,
    with_account: bool = True,
    compiled: CompiledPolicy | None = None,
) -> list[Verdict]:
    accounts: dict[str, Account] = {}
    if with_account:
        record = Account.model_validate(account or BASE_ACCOUNT)
        accounts[record.account_ref] = record
    prefs: dict[str, Preference] = {}
    if preference is not None:
        pref = Preference.model_validate(preference)
        prefs[pref.borrower_id] = pref
    batch = BatchInputs(
        calls=[Call.model_validate(c) for c in calls],
        accounts=accounts,
        preferences=prefs,
        preferences_supplied=True,
    )
    return run_batch(batch, compiled or policy()).verdicts


def audit_one(call: dict[str, Any], **kwargs: Any) -> Verdict:
    verdicts = audit([call], **kwargs)
    assert len(verdicts) == 1
    return verdicts[0]
