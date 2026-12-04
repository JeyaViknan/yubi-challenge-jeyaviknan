"""I3 - uncertainty never becomes PASS on a critical rule: low ASR on evidence turns,
missing turns, missing events, unknown purposes, and a judge that times out, is down or
answers nonsense give ESCALATE (or FAIL), never PASS."""

import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from tests.helpers import CLEAN_TURNS, audit_one, build_call, policy_with_band_judge
from voxassure.fuzzy.judges import HttpJudge
from voxassure.schema import Tier, VerdictKind

UNSAFE = "A: Your EMI of ₹12,540 is overdue. Please pay today."


def _not_pass(verdict_kind: VerdictKind) -> bool:
    return verdict_kind in (VerdictKind.FAIL, VerdictKind.ESCALATE)


@pytest.mark.parametrize("asr", [0.1, 0.3, 0.49])
def test_inv_i03_low_asr_agent_turn_escalates(asr: float) -> None:
    turns = list(CLEAN_TURNS)
    turns[4] = {"speaker": "agent", "text": "Your EMI is overdue.", "asr_conf": asr}
    verdict = audit_one(build_call(turns=turns))
    assert verdict.verdict is VerdictKind.ESCALATE


@pytest.mark.parametrize("asr", [0.5, 0.55, 0.59])
def test_inv_i03_low_asr_evidence_turn_never_passes(asr: float) -> None:
    turns = [CLEAN_TURNS[0], "C: Yes.", {"speaker": "agent", "text": UNSAFE[3:], "asr_conf": asr}]
    verdict = audit_one(build_call(turns=turns, events=[]))
    assert _not_pass(verdict.verdict)


@pytest.mark.parametrize("missing", [[1], [3], [5], [2, 3]])
def test_inv_i03_missing_turns_escalate(missing: list[int]) -> None:
    verdict = audit_one(build_call(drop_turns=missing))
    assert _not_pass(verdict.verdict)
    assert "SYS-INCOMPLETE" in {f.rule for f in verdict.findings}


def test_inv_i03_missing_event_stream_with_disclosure_escalates() -> None:
    verdict = audit_one(build_call(no_events=True))
    assert verdict.verdict is VerdictKind.ESCALATE
    assert "R3" in verdict.degraded_rules


def test_inv_i03_unordered_verification_event_does_not_prove_precedence() -> None:
    events = [{"type": "tool_call", "name": "verify_identity", "result": "success"}]
    verdict = audit_one(build_call(events=events))  # no timestamp: cannot be ordered
    assert verdict.verdict is VerdictKind.ESCALATE


def test_inv_i03_unknown_purpose_gets_the_strictest_pack() -> None:
    verdict = audit_one(build_call(purpose="something-new"))
    assert "R1" in verdict.rules_evaluated
    assert "R9" in verdict.rules_evaluated


def test_inv_i03_unknown_time_zone_escalates_calling_window() -> None:
    verdict = audit_one(build_call(tz="Mars/Olympus"))
    assert verdict.verdict is VerdictKind.ESCALATE
    assert "R1" in {f.rule for f in verdict.findings}


# --- T3 judge failures ----------------------------------------------------------------

THREAT = "We will inform your employer and relatives about this loan."
GRIEVANCE = " For any complaint you can contact our grievance officer."


def _threat_call() -> dict[str, Any]:
    turns = list(CLEAN_TURNS)
    turns[6] = "A: " + THREAT + GRIEVANCE
    return build_call(turns=turns)


def _assert_escalated_by_fuzzy(verdict_kind: VerdictKind, findings: Any) -> None:
    assert verdict_kind is VerdictKind.ESCALATE
    fuzzy = [f for f in findings if f.rule in ("R4", "R5b", "R6")]
    assert fuzzy
    assert all(f.outcome.value == "uncertain" and f.tier is Tier.T3 for f in fuzzy)


@pytest.fixture
def judge_server() -> Iterator[tuple[str, dict[str, str]]]:
    state = {"mode": "slow"}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            if state["mode"] == "slow":
                time.sleep(0.4)
            body = {"slow": b'{"decision": "clear", "confidence": 1}', "nonsense": b"{oops"}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body[state["mode"]])

        def log_message(self, format: str, *args: Any) -> None:
            return

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/judge", state
    httpd.shutdown()
    httpd.server_close()


def test_inv_i03_judge_outage_escalates() -> None:
    judge = HttpJudge("http://127.0.0.1:9/judge", timeout_s=0.2, failure_limit=2)
    verdict = audit_one(_threat_call(), compiled=policy_with_band_judge(judge))
    _assert_escalated_by_fuzzy(verdict.verdict, verdict.findings)
    assert judge.calls == 2  # the circuit opened: later turns were not sent


def test_inv_i03_judge_timeout_escalates(judge_server: tuple[str, dict[str, str]]) -> None:
    url, _ = judge_server
    judge = HttpJudge(url, timeout_s=0.1)
    verdict = audit_one(_threat_call(), compiled=policy_with_band_judge(judge))
    _assert_escalated_by_fuzzy(verdict.verdict, verdict.findings)


def test_inv_i03_nonsense_judge_answer_escalates(judge_server: tuple[str, dict[str, str]]) -> None:
    url, state = judge_server
    state["mode"] = "nonsense"
    verdict = audit_one(_threat_call(), compiled=policy_with_band_judge(HttpJudge(url)))
    _assert_escalated_by_fuzzy(verdict.verdict, verdict.findings)


@pytest.mark.parametrize("asr", [0.55, 0.65, 0.75])
def test_inv_i03_shaky_asr_threat_is_never_cleared(asr: float) -> None:
    turns = list(CLEAN_TURNS)
    turns[6] = {"speaker": "agent", "text": THREAT + GRIEVANCE, "asr_conf": asr}
    verdict = audit_one(build_call(turns=turns))
    assert _not_pass(verdict.verdict)
    r6 = [f for f in verdict.findings if f.rule == "R6"]
    assert [f.outcome.value for f in r6] == ["uncertain"]
