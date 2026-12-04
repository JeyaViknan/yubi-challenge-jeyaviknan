"""Tamper-evident audit log: append-only JSONL where every record is chained to the last.

Each line is the canonical JSON of a record that carries `index`, `prev_hash` and

    hash = sha256(prev_hash || canonical_json(record without "hash"))

so changing any byte of any line breaks that line (its JSON, its canonical form or its
hash) and every later `prev_hash` link. `verify_log` reports the first broken index. The
head hash (the last record's) is printed in the assurance statement, so cutting records
off the end is caught by comparing heads, and by the closing `run_end` record.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxassure.canonical import canonical_json, sha256_hex

GENESIS = "0" * 64


def chain(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Number the records and link them; returns the records as written."""
    chained = []
    previous = GENESIS
    for index, record in enumerate(records):
        body = {**record, "index": index, "prev_hash": previous}
        digest = sha256_hex(previous + canonical_json(body))
        chained.append({**body, "hash": digest})
        previous = digest
    return chained


def write_log(path: Path, records: list[dict[str, Any]]) -> str:
    """Write the chained log and return its head hash."""
    chained = chain(records)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in chained:
            handle.write(canonical_json(record) + "\n")
    return chained[-1]["hash"] if chained else GENESIS


@dataclass(frozen=True)
class LogCheck:
    ok: bool
    records: int
    head: str
    first_bad_index: int | None = None
    reason: str = ""


def verify_log(path: Path) -> LogCheck:
    return check_log(path.read_bytes())


def check_log(data: bytes) -> LogCheck:
    """Walk the chain; the first record that fails any check is reported by index."""
    previous = GENESIS
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    count = 0
    for index, raw in enumerate(lines):
        problem = _check_line(raw, index, previous)
        if problem:
            return LogCheck(False, index, previous, index, problem)
        previous = json.loads(raw)["hash"]
        count += 1
    if count == 0:
        return LogCheck(False, 0, GENESIS, 0, "the log is empty")
    if json.loads(lines[-1]).get("type") != "run_end":
        return LogCheck(False, count, previous, count, "the log ends without a run_end record")
    return LogCheck(True, count, previous)


def _check_line(raw: bytes, index: int, previous: str) -> str:
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "not valid JSON"
    if not isinstance(record, dict):
        return "not a JSON object"
    if canonical_json(record).encode("utf-8") != raw:
        return "not in canonical form (edited)"
    if record.get("index") != index:
        return f"index is {record.get('index')!r}, expected {index}"
    if record.get("prev_hash") != previous:
        return "prev_hash does not match the previous record's hash"
    body = {key: value for key, value in record.items() if key != "hash"}
    if sha256_hex(previous + canonical_json(body)) != record.get("hash"):
        return "hash does not match the record's content"
    return ""
