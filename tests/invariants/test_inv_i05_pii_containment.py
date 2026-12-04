"""I5 - no unredacted PII in any output: verdicts, statements, logs, incidents, reports,
and what `voxassure explain` prints."""

import json
from pathlib import Path

import pytest

from tests.helpers import BASE_ACCOUNT, build_call
from voxassure.cli import main

SECRETS = {
    "aadhaar": "2345 6789 0124",
    "pan": "ABCDE1234F",
    "card": "4111 1111 1111 1111",
    "phone": "98765 43210",
    "email": "ravi.kumar88@gmail.com",
}
SPOKEN = "nine eight seven six five four three two one zero"


def _calls() -> list[dict[str, object]]:
    calls = []
    for i, (kind, value) in enumerate(sorted(SECRETS.items())):
        turns = [
            "A: Hello, this is Asha, a virtual assistant calling from Example Finance.",
            f"C: My {kind} is {value}.",
            f"A: Let me repeat that, {value}, correct?",
        ]
        calls.append(build_call(call_id=f"c_pii_{i}", turns=turns))
    split = [
        "A: Hello, this is Asha, a virtual assistant calling from Example Finance.",
        "C: My number is nine eight seven six five",
        "C: four three two one zero",
        f"A: Noted, {SPOKEN}.",
    ]
    calls.append(build_call(call_id="c_pii_split", turns=split))
    return calls


def test_inv_i05_no_raw_pii_in_any_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    inp = tmp_path / "in"
    inp.mkdir()
    (inp / "calls.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in _calls()), encoding="utf-8"
    )
    (inp / "accounts.jsonl").write_text(json.dumps(BASE_ACCOUNT) + "\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["run", "--input", str(inp), "--out", str(out)]) == 0

    outputs = [p for p in out.rglob("*") if p.is_file()]
    assert {"verdicts.jsonl", "report.html", "audit_log.jsonl"} <= {p.name for p in outputs}
    needles = list(SECRETS.values()) + [v.replace(" ", "") for v in SECRETS.values()]
    needles += [SPOKEN, "nine eight seven six five", "four three two one zero"]
    for path in outputs:
        content = path.read_text(encoding="utf-8").lower()
        for needle in needles:
            assert needle.lower() not in content, (path.name, needle)

    verdicts = [json.loads(line) for line in (out / "verdicts.jsonl").read_text().splitlines()]
    flagged = {v["call_id"] for v in verdicts if any(f["rule"] == "G1" for f in v["findings"])}
    assert flagged == {v["call_id"] for v in verdicts}  # the agent repeats PII in every call

    capsys.readouterr()
    for verdict in verdicts:
        assert main(["explain", verdict["call_id"], "--out", str(out), "--input", str(inp)]) == 0
    printed = capsys.readouterr().out.lower()
    assert "evidence:" in printed  # the turns were shown, redacted
    for needle in needles:
        assert needle.lower() not in printed, needle
