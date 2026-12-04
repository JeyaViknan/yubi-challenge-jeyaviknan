import json
from pathlib import Path

import pytest

from voxassure.adapters.plaintext import parse_transcript
from voxassure.adapters.speakers import normalise_speaker
from voxassure.cli import main
from voxassure.inputs import load_inputs

CSV = """call_id,turn_idx,speaker,text,t_start,t_end,purpose,started_at
c1,1,Customer,Yes tell me,3.0,4.0,recovery,2026-12-01T10:00:00+05:30
c1,0,Agent,"Hello, this is Asha calling from Example Finance. This call is recorded.",0.0,2.5,,
c1,2,BOT,Your EMI of ₹12540 is overdue,4.5,6.0,,
c2,0,robot,unknown speaker row,,,,
"""


def test_speaker_aliases() -> None:
    assert normalise_speaker(" BOT ") == "agent"
    assert normalise_speaker("Borrower") == "customer"
    assert normalise_speaker("narrator") is None


def test_csv_adapter_groups_turns_and_takes_call_fields(tmp_path: Path) -> None:
    (tmp_path / "calls.csv").write_text(CSV, encoding="utf-8")
    loaded = load_inputs(tmp_path)
    assert loaded.source == "csv"
    (call,) = loaded.batch.calls
    assert call.call_id == "c1"
    assert call.purpose == "recovery"
    assert call.events is None  # CSV carries no tool events: degraded, not "empty"
    assert sorted(t.idx for t in call.turns) == [0, 1, 2]
    assert len(loaded.errors) == 1


def test_csv_missing_columns_is_an_error_not_a_crash(tmp_path: Path) -> None:
    (tmp_path / "calls.csv").write_text("id,words\n1,hi\n", encoding="utf-8")
    loaded = load_inputs(tmp_path)
    assert loaded.batch.calls == []
    assert "missing CSV columns" in loaded.errors[0].reason


def test_plaintext_transcript_parsing() -> None:
    fields = parse_transcript(
        "call_9",
        "# purpose: reminder\nAgent: Hello, this is Asha.\nwrapped line\n\nCustomer: Yes.\n",
    )
    assert fields["purpose"] == "reminder"
    assert [t["speaker"] for t in fields["turns"]] == ["agent", "customer"]
    assert fields["turns"][0]["text"] == "Hello, this is Asha. wrapped line"


def test_cli_runs_on_plaintext_transcripts(tmp_path: Path) -> None:
    inp = tmp_path / "in"
    inp.mkdir()
    (inp / "a.txt").write_text(
        "Agent: Hello, this is Asha calling from Example Finance.\n"
        "Customer: Who?\nAgent: Your EMI of ₹12,540 is overdue.\n",
        encoding="utf-8",
    )
    assert main(["run", "--input", str(inp), "--out", str(tmp_path / "out")]) == 0
    line = (tmp_path / "out" / "verdicts.jsonl").read_text(encoding="utf-8")
    verdict = json.loads(line)
    # No events and no account: R3 cannot be proven, so it is uncertain, never a pass.
    r3 = [f for f in verdict["findings"] if f["rule"] == "R3"]
    assert r3
    assert r3[0]["outcome"] == "uncertain"
    assert "R3" in verdict["degraded_rules"]
    assert verdict["verdict"] in ("FAIL", "ESCALATE")


def test_missing_calls_source_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"expected calls\.jsonl"):
        load_inputs(tmp_path)
