"""Plain-text transcript adapter: one call per .txt file.

Each non-empty line is "<Speaker>: <text>"; a line without a recognised speaker prefix
continues the previous turn. Optional header lines "# key: value" set call fields such as
purpose or started_at. The file name (without .txt) is the call_id. There are no
timestamps, ASR scores or tool events, so timing and event rules run in degraded mode.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from voxassure.adapters.csv_turns import CALL_COLUMNS
from voxassure.adapters.jsonl import IngestError
from voxassure.adapters.speakers import normalise_speaker
from voxassure.schema import Call

_LINE_RE = re.compile(r"^\s*([A-Za-z][\w ]{0,20}?)\s*:\s*(.*)$")
_HEADER_RE = re.compile(r"^\s*#\s*(\w+)\s*:\s*(.+?)\s*$")


def parse_transcript(call_id: str, text: str) -> dict[str, Any]:
    fields: dict[str, Any] = {"call_id": call_id}
    turns: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        header = _HEADER_RE.match(line)
        if header and header.group(1) in CALL_COLUMNS and not turns:
            fields[header.group(1)] = header.group(2)
            continue
        match = _LINE_RE.match(line)
        speaker = normalise_speaker(match.group(1)) if match else None
        if match and speaker is not None:
            turns.append({"idx": len(turns), "speaker": speaker, "text": match.group(2).strip()})
        elif turns:
            turns[-1]["text"] = f"{turns[-1]['text']} {line.strip()}"
    fields["turns"] = turns
    return fields


def read_plaintext_dir(directory: Path) -> tuple[list[Call], list[IngestError]]:
    calls: list[Call] = []
    errors: list[IngestError] = []
    for path in sorted(directory.glob("*.txt")):
        try:
            fields = parse_transcript(path.stem, path.read_text(encoding="utf-8"))
            calls.append(Call.model_validate(fields))
        except (ValidationError, UnicodeDecodeError) as exc:
            errors.append(IngestError(path.name, 0, f"unreadable transcript: {type(exc).__name__}"))
    return calls, errors
