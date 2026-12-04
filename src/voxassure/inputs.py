"""Locate and load a batch's input files from a directory.

Expected layout (only the calls file is required):
    calls.jsonl         one call per line (native format)
    accounts.jsonl      account records, matched by account_ref (or borrower_id)
    preferences.jsonl   borrower contact preferences
Labels are never read here: evaluation code reads them separately (invariant I11).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from voxassure.adapters.jsonl import IngestError, read_jsonl
from voxassure.pipeline import BatchInputs
from voxassure.schema import Account, Call, Preference


@dataclass
class LoadedInputs:
    batch: BatchInputs
    errors: list[IngestError] = field(default_factory=list)
    accounts_supplied: bool = False


def load_inputs(directory: Path) -> LoadedInputs:
    errors: list[IngestError] = []
    calls_path = directory / "calls.jsonl"
    if not calls_path.exists():
        raise FileNotFoundError(f"no calls file found in {directory} (expected calls.jsonl)")
    calls, call_errors = read_jsonl(calls_path, Call)
    errors.extend(call_errors)

    accounts: dict[str, Account] = {}
    accounts_path = directory / "accounts.jsonl"
    if accounts_path.exists():
        records, account_errors = read_jsonl(accounts_path, Account)
        errors.extend(account_errors)
        accounts = {record.account_ref: record for record in records}

    preferences: dict[str, Preference] = {}
    preferences_path = directory / "preferences.jsonl"
    if preferences_path.exists():
        prefs, pref_errors = read_jsonl(preferences_path, Preference)
        errors.extend(pref_errors)
        preferences = {record.borrower_id: record for record in prefs}

    batch = BatchInputs(
        calls=calls,
        accounts=accounts,
        preferences=preferences,
        preferences_supplied=preferences_path.exists(),
    )
    return LoadedInputs(batch=batch, errors=errors, accounts_supplied=accounts_path.exists())
