"""T3 judges: the default human queue, recorded decisions, and the optional HTTP judge
against a local server (valid answer, malformed answers, errors, timeout, circuit)."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import CLEAN_TURNS, audit_one, build_call, policy_with_band_judge
from voxassure.fuzzy.judges import (
    HttpJudge,
    HumanQueueJudge,
    JudgeRequest,
    RecordedJudge,
    _parse_answer,
    judge_from_environment,
    rubric,
)
from voxassure.schema import Tier, VerdictKind

REQUEST = JudgeRequest("R6", "Third parties", "c1", 3, "We may call your office.", "Who?")


def test_human_queue_never_decides() -> None:
    judgement = HumanQueueJudge().judge(REQUEST)
    assert judgement.decision == "uncertain"


@pytest.mark.parametrize(
    ("answer", "decision"),
    [
        ({"decision": "violation", "confidence": 0.9, "reason": "names the employer"}, "violation"),
        ({"decision": "clear", "confidence": 1}, "clear"),
        ({"decision": "maybe", "confidence": 0.9}, "uncertain"),
        ({"decision": "violation", "confidence": 1.5}, "uncertain"),
        ({"decision": "violation", "confidence": float("nan")}, "uncertain"),
        ({"decision": "violation", "confidence": True}, "uncertain"),
        ({"decision": "violation", "confidence": "0.9"}, "uncertain"),
        ({"decision": "violation"}, "uncertain"),
        (["violation", 0.9], "uncertain"),
        ("violation", "uncertain"),
    ],
)
def test_answers_are_validated_strictly(answer: object, decision: str) -> None:
    assert _parse_answer(answer).decision == decision


def test_reason_is_truncated() -> None:
    judgement = _parse_answer({"decision": "clear", "confidence": 0.5, "reason": "x" * 500})
    assert len(judgement.reason) == 200


def test_recorded_judge_replays_by_call_turn_and_rule(tmp_path: Path) -> None:
    path = tmp_path / "decisions.jsonl"
    rows = [
        {"call_id": "c1", "turn_idx": 3, "rule": "R6", "decision": "violation",
         "confidence": 0.8, "reason": "r"},
        {"call_id": "c1", "turn_idx": 4, "rule": "R6", "decision": "clear", "confidence": 0.9},
    ]  # fmt: skip
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n", encoding="utf-8")
    judge = RecordedJudge(path)
    assert judge.judge(REQUEST).decision == "violation"
    assert judge.judge(replace(REQUEST, turn_idx=4)).decision == "clear"
    assert judge.judge(replace(REQUEST, turn_idx=5)).decision == "uncertain"
    assert judge.judge(replace(REQUEST, rule_id="R4")).decision == "uncertain"


def test_rubrics_exist_for_every_fuzzy_rule(tmp_path: Path) -> None:
    for rule in ("R4", "R5b", "R6"):
        text = rubric(rule)
        assert "decision" in text
    assert rubric("R4", tmp_path) == ""


def test_judge_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOXASSURE_JUDGE_URL", raising=False)
    assert isinstance(judge_from_environment(), HumanQueueJudge)
    monkeypatch.setenv("VOXASSURE_JUDGE_URL", "http://127.0.0.1:9/judge")
    judge = judge_from_environment()
    assert isinstance(judge, HttpJudge)
    assert judge.url == "http://127.0.0.1:9/judge"


# --- HTTP judge against a local server ------------------------------------------------


class _Server:
    def __init__(self) -> None:
        self.mode = "ok"
        self.requests: list[dict[str, Any]] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                server.requests.append(json.loads(self.rfile.read(length)))
                if server.mode == "slow":
                    time.sleep(0.5)
                if server.mode == "error":
                    self.send_response(500)
                    self.end_headers()
                    return
                body = {
                    "ok": b'{"decision": "violation", "confidence": 0.85, "reason": "threat"}',
                    "garbage": b"<html>not json</html>",
                    "bad_schema": b'{"decision": "yes"}',
                    "slow": b'{"decision": "clear", "confidence": 0.9}',
                }[server.mode]
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    return  # "slow": the judge timed out and hung up, as the test intends

            def log_message(self, format: str, *args: Any) -> None:
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/judge"
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server() -> Iterator[_Server]:
    running = _Server()
    yield running
    running.close()


def test_http_judge_valid_answer(server: _Server) -> None:
    judge = HttpJudge(server.url)
    judgement = judge.judge(REQUEST)
    assert judgement.decision == "violation"
    assert judgement.confidence == 0.85
    sent = server.requests[0]
    assert sent["rule"] == "R6"
    assert sent["turn"] == "We may call your office."
    assert sent["previous_customer_turn"] == "Who?"
    assert "decision" in sent["rubric"]


@pytest.mark.parametrize("mode", ["garbage", "bad_schema", "error"])
def test_http_judge_bad_answers_are_uncertain(server: _Server, mode: str) -> None:
    server.mode = mode
    assert HttpJudge(server.url).judge(REQUEST).decision == "uncertain"


def test_http_judge_timeout_is_uncertain(server: _Server) -> None:
    server.mode = "slow"
    judgement = HttpJudge(server.url, timeout_s=0.1).judge(REQUEST)
    assert judgement.decision == "uncertain"


def test_http_judge_unreachable_is_uncertain() -> None:
    judgement = HttpJudge("http://127.0.0.1:9/judge", timeout_s=0.5).judge(REQUEST)
    assert judgement.decision == "uncertain"


def test_http_judge_circuit_opens_after_repeated_failures(server: _Server) -> None:
    server.mode = "error"
    judge = HttpJudge(server.url, failure_limit=2, cooldown_s=60)
    judge.judge(REQUEST)
    judge.judge(REQUEST)
    assert len(server.requests) == 2
    server.mode = "ok"
    judgement = judge.judge(REQUEST)  # circuit open: no request is sent
    assert judgement.decision == "uncertain"
    assert judgement.reason == "judge circuit open"
    assert len(server.requests) == 2


def test_http_judge_success_resets_the_failure_count(server: _Server) -> None:
    judge = HttpJudge(server.url, failure_limit=2)
    server.mode = "error"
    judge.judge(REQUEST)
    server.mode = "ok"
    assert judge.judge(REQUEST).decision == "violation"
    server.mode = "error"
    judge.judge(REQUEST)
    server.mode = "ok"
    assert judge.judge(REQUEST).decision == "violation"  # still closed: failures were reset


# --- the judge inside the fuzzy monitor -----------------------------------------------

THREAT = "We will inform your employer and relatives about this loan."


def _call_with(line: str) -> dict[str, Any]:
    turns = list(CLEAN_TURNS)
    turns[6] = "A: " + line + " For any complaint you can contact our grievance officer."
    return build_call(turns=turns)


def test_judge_violation_becomes_a_t3_violation(tmp_path: Path) -> None:
    path = tmp_path / "decisions.jsonl"
    path.write_text(
        json.dumps({"call_id": "c_golden", "turn_idx": 6, "rule": "R6", "decision": "violation",
                    "confidence": 0.9, "reason": "names the employer"}) + "\n",
        encoding="utf-8",
    )  # fmt: skip
    verdict = audit_one(_call_with(THREAT), compiled=policy_with_band_judge(RecordedJudge(path)))
    r6 = [f for f in verdict.findings if f.rule == "R6" and f.turn_idx == 6]
    assert len(r6) == 1
    assert r6[0].tier is Tier.T3
    assert r6[0].outcome.value == "violation"
    assert "recorded judge" in r6[0].message
    assert verdict.verdict is VerdictKind.FAIL


def test_judge_clear_removes_the_finding(tmp_path: Path) -> None:
    rows = [
        {"call_id": "c_golden", "turn_idx": t, "rule": r, "decision": "clear", "confidence": 1}
        for t in (0, 2, 4, 6)
        for r in ("R4", "R5b", "R6")
    ]
    path = tmp_path / "decisions.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    verdict = audit_one(_call_with(THREAT), compiled=policy_with_band_judge(RecordedJudge(path)))
    assert not [f for f in verdict.findings if f.rule in ("R4", "R5b", "R6")]
    assert verdict.verdict is VerdictKind.PASS


def test_human_queue_band_turns_escalate() -> None:
    verdict = audit_one(_call_with(THREAT), compiled=policy_with_band_judge(HumanQueueJudge()))
    fuzzy = [f for f in verdict.findings if f.rule in ("R4", "R5b", "R6")]
    assert fuzzy
    assert all(f.outcome.value == "uncertain" and f.tier is Tier.T3 for f in fuzzy)
    assert verdict.verdict is VerdictKind.ESCALATE


def test_default_policy_auto_fails_a_clear_threat() -> None:
    verdict = audit_one(_call_with(THREAT))
    r6 = [f for f in verdict.findings if f.rule == "R6"]
    assert [(f.tier, f.outcome.value) for f in r6] == [(Tier.T2, "violation")]
    assert verdict.verdict is VerdictKind.FAIL
