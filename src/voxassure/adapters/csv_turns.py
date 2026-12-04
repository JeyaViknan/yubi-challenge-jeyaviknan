"""Turn-level CSV adapter.

Required columns: call_id, turn_idx, speaker, text. Optional: t_start, t_end, asr_conf,
and any call-level columns (purpose, started_at, borrower_id, account_ref, agent_id,
agent_version, language, tz), taken from the call's first row. A CSV has no tool events,
so events are recorded as missing and event-dependent rules run in degraded mode.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from voxassure.adapters.jsonl import IngestError
from voxassure.adapters.speakers import normalise_speaker
from voxassure.schema import Call

CALL_COLUMNS = (
    "borrower_id", "account_ref", "agent_id", "agent_version", "purpose", "language", "tz",
    "started_at", "ended_at",
)  # fmt: skip
REQUIRED = ("call_id", "turn_idx", "speaker", "text")


def _optional_float(value: str | None) -> float | None:
    if value is None or value.strip() == "":
        return None
    return float(value)


def read_csv_turns(path: Path) -> tuple[list[Call], list[IngestError]]:
    errors: list[IngestError] = []
    turns: dict[str, list[dict[str, Any]]] = {}
    meta: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = [name.strip() for name in reader.fieldnames or []]
        missing = [name for name in REQUIRED if name not in header]
        if missing:
            return [], [IngestError(path.name, 1, f"missing CSV columns: {missing}")]
        for line_no, row in enumerate(reader, start=2):
            row = {key.strip(): (value or "") for key, value in row.items() if key is not None}
            speaker = normalise_speaker(row["speaker"])
            if speaker is None:
                errors.append(
                    IngestError(path.name, line_no, f"unknown speaker {row['speaker']!r}")
                )
                continue
            try:
                turn = {
                    "idx": int(row["turn_idx"]),
                    "speaker": speaker,
                    "text": row["text"],
                    "t_start": _optional_float(row.get("t_start")),
                    "t_end": _optional_float(row.get("t_end")),
                    "asr_conf": _optional_float(row.get("asr_conf")),
                }
            except ValueError as exc:
                errors.append(IngestError(path.name, line_no, f"bad number: {exc}"))
                continue
            call_id = row["call_id"].strip()
            turns.setdefault(call_id, []).append(turn)
            if call_id not in meta:
                meta[call_id] = {c: row[c] for c in CALL_COLUMNS if row.get(c, "").strip()}

    calls: list[Call] = []
    for call_id in sorted(turns):
        try:
            calls.append(
                Call.model_validate({"call_id": call_id, **meta[call_id], "turns": turns[call_id]})
            )
        except ValidationError as exc:
            errors.append(IngestError(path.name, 0, f"call {call_id}: {exc.errors()[0]['msg']}"))
    return calls, errors
