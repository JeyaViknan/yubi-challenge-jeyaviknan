"""Native JSONL adapter.

A malformed line never crashes the run: it becomes an `IngestError` record that the
report lists, and the rest of the file is still processed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError


@dataclass(frozen=True)
class IngestError:
    source: str
    line_no: int
    reason: str

    def as_dict(self) -> dict[str, object]:
        return {"source": self.source, "line_no": self.line_no, "reason": self.reason}


def read_jsonl[M: BaseModel](path: Path, model: type[M]) -> tuple[list[M], list[IngestError]]:
    """Parse and validate every non-blank line of `path` as `model`."""
    records: list[M] = []
    errors: list[IngestError] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(IngestError(path.name, line_no, f"invalid JSON: {exc.msg}"))
                continue
            try:
                records.append(model.model_validate(raw))
            except ValidationError as exc:
                first = exc.errors()[0]
                where = ".".join(str(part) for part in first["loc"])
                errors.append(IngestError(path.name, line_no, f"schema: {where}: {first['msg']}"))
    return records, errors
