"""Locate and load a batch's input files from a directory.

Expected layout (one calls source is required; the first found wins):
    calls.jsonl         one call per line (native format)
    calls.csv           one turn per row (call_id, turn_idx, speaker, text, ...)
    *.txt               one plain-text transcript per file ("Agent: ..." / "Customer: ...")
    accounts.jsonl      account records, matched by account_ref (or borrower_id)
    preferences.jsonl   borrower contact preferences
Labels are never read here: evaluation code reads them separately (invariant I11).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from voxassure.adapters.csv_turns import read_csv_turns
from voxassure.adapters.jsonl import IngestError, read_jsonl
from voxassure.adapters.plaintext import read_plaintext_dir
from voxassure.pipeline import BatchInputs
from voxassure.schema import Account, Call, Preference


@dataclass
class LoadedInputs:
    batch: BatchInputs
    errors: list[IngestError] = field(default_factory=list)
    accounts_supplied: bool = False
    source: str = "jsonl"


def load_inputs(directory: Path) -> LoadedInputs:
    errors: list[IngestError] = []
    calls, call_errors, source = _read_calls(directory)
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
    return LoadedInputs(
        batch=batch, errors=errors, accounts_supplied=accounts_path.exists(), source=source
    )


def _read_calls(directory: Path) -> tuple[list[Call], list[IngestError], str]:
    if not directory.is_dir():
        raise FileNotFoundError(f"input folder not found: {directory}")
    jsonl = directory / "calls.jsonl"
    if jsonl.exists():
        calls, errors = read_jsonl(jsonl, Call)
        return calls, errors, "jsonl"
    csv_path = directory / "calls.csv"
    if csv_path.exists():
        calls, errors = read_csv_turns(csv_path)
        return calls, errors, "csv"
    if any(directory.glob("*.txt")):
        calls, errors = read_plaintext_dir(directory)
        return calls, errors, "plaintext"
    raise FileNotFoundError(
        f"no calls found in {directory}: expected calls.jsonl, calls.csv or *.txt transcripts"
    )
