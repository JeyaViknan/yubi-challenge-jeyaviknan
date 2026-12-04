"""Canonical JSON and hashing helpers.

Every byte the auditor writes goes through these functions, so that identical inputs
always produce byte-identical outputs (invariant I2).
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any


def _default(value: object) -> object:
    """Serialise the few non-JSON types we use, in a stable way."""
    if isinstance(value, Decimal):
        # Normalised string form: Decimal("12540.00") and Decimal("12540") both become "12540".
        return format(value.normalize(), "f")
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Return JSON with sorted keys, fixed separators, no NaN, and raw UTF-8 text."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
        default=_default,
    )


def sha256_hex(data: str | bytes) -> str:
    """SHA-256 of a string (UTF-8 encoded) or bytes, as lowercase hex."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def hash_value(value: Any) -> str:
    """SHA-256 of the canonical JSON form of a value."""
    return sha256_hex(canonical_json(value))


def hash_file(path: Path) -> str:
    """SHA-256 of a file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_jsonl(path: Path, records: list[Any]) -> None:
    """Write one canonical JSON document per line, with a trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(canonical_json(record))
            handle.write("\n")


def write_json(path: Path, value: Any) -> None:
    """Write a single canonical JSON document followed by a newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(canonical_json(value))
        handle.write("\n")
