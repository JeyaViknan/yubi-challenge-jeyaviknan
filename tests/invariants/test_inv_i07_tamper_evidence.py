"""I7 - tamper evidence: any single-byte change to the audit log is found, at its line.

Each line carries index, prev_hash and hash = sha256(prev_hash + canonical record), so an
edited line fails its own checks (JSON, canonical form, index, prev_hash or hash) before
any later line is read. Deleting, swapping, inserting or appending lines breaks the index
and prev_hash links; cutting lines off the end loses the closing run_end record. Someone
able to rewrite the whole chain can make it verify again, but its head then differs from
the head printed in the assurance statement.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from voxassure.auditlog import chain, check_log, verify_log, write_log
from voxassure.canonical import canonical_json
from voxassure.cli import main

RECORDS = [
    {"type": "run_start", "calls": 4, "note": "₹ 12,540 · Pune"},
    *({"type": "verdict", "call_id": f"c_{i:06d}", "verdict": "PASS"} for i in range(4)),
    {"type": "run_end", "records": 6},
]


@pytest.fixture(scope="module")
def log(tmp_path_factory: pytest.TempPathFactory) -> tuple[bytes, str]:
    path = tmp_path_factory.mktemp("log") / "audit_log.jsonl"
    head = write_log(path, RECORDS)
    return path.read_bytes(), head


def _line_of(data: bytes) -> list[int]:
    """The line index of every byte (a line owns its trailing newline)."""
    owner, line = [], 0
    for byte in data:
        owner.append(line)
        if byte == ord("\n"):
            line += 1
    return owner


def test_inv_i07_intact_log_verifies(log: tuple[bytes, str]) -> None:
    data, head = log
    check = check_log(data)
    assert (check.ok, check.records, check.head, check.first_bad_index) == (True, 6, head, None)


def test_inv_i07_every_single_byte_flip_is_found_at_its_line(log: tuple[bytes, str]) -> None:
    data, _ = log
    owner = _line_of(data)
    for position in range(len(data)):
        mutated = bytearray(data)
        mutated[position] ^= 0x01
        check = check_log(bytes(mutated))
        assert not check.ok, position
        assert check.first_bad_index == owner[position], (position, check.reason)


def _log_bytes(records: list[dict[str, object]]) -> bytes:
    return b"".join(canonical_json(record).encode("utf-8") + b"\n" for record in chain(records))


@given(st.data())
def test_inv_i07_any_byte_value_at_any_position_is_found(data: st.DataObject) -> None:
    raw = _log_bytes(RECORDS)
    position = data.draw(st.integers(0, len(raw) - 1))
    value = data.draw(st.integers(0, 255).filter(lambda v: v != raw[position]))
    mutated = bytearray(raw)
    mutated[position] = value
    check = check_log(bytes(mutated))
    assert not check.ok
    assert check.first_bad_index == _line_of(raw)[position]


def _lines(data: bytes) -> list[bytes]:
    return data.split(b"\n")[:-1]


def _join(lines: list[bytes]) -> bytes:
    return b"".join(line + b"\n" for line in lines)


def test_inv_i07_line_edits_are_found(log: tuple[bytes, str]) -> None:
    lines = _lines(log[0])
    assert _log_bytes(RECORDS) == log[0]  # the same bytes write_log wrote
    deleted = check_log(_join(lines[:2] + lines[3:]))
    assert (deleted.ok, deleted.first_bad_index) == (False, 2)
    swapped = check_log(_join([*lines[:1], lines[2], lines[1], *lines[3:]]))
    assert (swapped.ok, swapped.first_bad_index) == (False, 1)
    appended = check_log(_join([*lines, lines[-1]]))
    assert (appended.ok, appended.first_bad_index) == (False, 6)
    forged = json.loads(lines[3])
    forged["verdict"] = "FAIL"
    inserted = check_log(_join([*lines[:3], json.dumps(forged).encode(), *lines[3:]]))
    assert (inserted.ok, inserted.first_bad_index) == (False, 3)
    truncated = check_log(_join(lines[:-1]))
    assert (truncated.ok, truncated.first_bad_index) == (False, 5)
    assert "run_end" in truncated.reason
    empty = check_log(b"")
    assert (empty.ok, empty.first_bad_index) == (False, 0)
    assert not check_log(b"[1, 2]\n").ok


def test_inv_i07_a_rewritten_chain_verifies_but_its_head_changes(log: tuple[bytes, str]) -> None:
    _data, head = log
    edited = [dict(record) for record in RECORDS]
    edited[2]["verdict"] = "FAIL"
    check = check_log(_log_bytes(edited))
    assert check.ok
    assert check.head != head


def test_inv_i07_verify_log_command_on_a_real_run(
    tiny_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    statement = json.loads((tiny_run / "assurance.json").read_text(encoding="utf-8"))
    log_path = tmp_path / "audit_log.jsonl"
    shutil.copyfile(tiny_run / "audit_log.jsonl", log_path)
    check = verify_log(log_path)
    assert check.ok
    assert (check.records, check.head) == (
        statement["audit_log"]["records"],
        statement["audit_log"]["head"],
    )
    assert main(["verify-log", "--log", str(log_path)]) == 0
    assert f"OK: {check.records} records" in capsys.readouterr().out

    lines = _lines(log_path.read_bytes())
    middle = len(lines) // 2
    edited = bytearray(_join(lines))
    edited[len(_join(lines[:middle])) + 20] ^= 0x01  # one bit, 20 bytes into the record
    log_path.write_bytes(bytes(edited))
    assert main(["verify-log", "--log", str(log_path)]) == 1
    assert f"TAMPERED: record {middle}:" in capsys.readouterr().out
