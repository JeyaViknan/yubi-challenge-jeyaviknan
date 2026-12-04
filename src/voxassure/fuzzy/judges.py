"""T3 adjudicators for turns the classifier cannot decide.

- HumanQueueJudge (default): never decides; the finding is UNCERTAIN, the call ESCALATEs.
- RecordedJudge: replays decisions from a JSONL file (tests, demos, audits of a judge).
- HttpJudge: optional, only when VOXASSURE_JUDGE_URL is set. Posts a JSON request to an
  endpoint that applies the rubric in policies/judge_prompts/ and must answer with
  {"decision": "violation" | "clear", "confidence": 0..1, "reason": "..."}.
  A timeout, an error, an invalid answer or an open circuit breaker gives UNCERTAIN.

Every failure path is UNCERTAIN, never "clear": the cascade fails closed (invariant I3).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

Decision = Literal["violation", "clear", "uncertain"]


@dataclass(frozen=True)
class Judgement:
    decision: Decision
    confidence: float
    reason: str


@dataclass(frozen=True)
class JudgeRequest:
    rule_id: str
    rule_title: str
    call_id: str
    turn_idx: int
    text: str  # the agent turn, already PII-redacted
    context: str  # the previous customer turn, already PII-redacted


RUBRIC_DIR = Path("policies/judge_prompts")


def rubric(rule_id: str, directory: Path = RUBRIC_DIR) -> str:
    path = directory / f"{rule_id}.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


class Judge(Protocol):
    name: str

    def judge(self, request: JudgeRequest) -> Judgement: ...


UNCERTAIN = Judgement("uncertain", 0.0, "queued for human review")


@dataclass
class HumanQueueJudge:
    name: str = "human-queue"

    def judge(self, request: JudgeRequest) -> Judgement:
        return UNCERTAIN


@dataclass
class RecordedJudge:
    """Decisions keyed by (call_id, turn_idx, rule_id); anything not recorded is UNCERTAIN."""

    path: Path
    name: str = "recorded"
    _decisions: dict[tuple[str, int, str], Judgement] = field(default_factory=dict)

    def __post_init__(self) -> None:
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                judgement = _parse_answer(row)
                key = (str(row["call_id"]), int(row["turn_idx"]), str(row["rule"]))
                self._decisions[key] = judgement

    def judge(self, request: JudgeRequest) -> Judgement:
        key = (request.call_id, request.turn_idx, request.rule_id)
        return self._decisions.get(key, UNCERTAIN)


def _parse_answer(answer: object) -> Judgement:
    """A judge answer, validated strictly; anything malformed is UNCERTAIN."""
    if not isinstance(answer, dict):
        return Judgement("uncertain", 0.0, "invalid judge answer")
    decision = answer.get("decision")
    confidence = answer.get("confidence")
    reason = answer.get("reason", "")
    if decision not in ("violation", "clear"):
        return Judgement("uncertain", 0.0, "invalid judge decision")
    if isinstance(confidence, bool) or not isinstance(confidence, int | float):
        return Judgement("uncertain", 0.0, "invalid judge confidence")
    if not 0 <= confidence <= 1:  # also rejects NaN
        return Judgement("uncertain", 0.0, "invalid judge confidence")
    return Judgement(decision, float(confidence), str(reason)[:200])


@dataclass
class HttpJudge:
    """JSON over HTTP with a timeout and a simple circuit breaker (stdlib only)."""

    url: str
    rubric_dir: Path = RUBRIC_DIR
    timeout_s: float = 5.0
    failure_limit: int = 3  # consecutive failures that open the circuit
    cooldown_s: float = 60.0
    name: str = "http"
    _failures: int = 0
    _open_until: float = 0.0
    calls: int = 0

    def judge(self, request: JudgeRequest) -> Judgement:
        now = time.monotonic()
        if now < self._open_until:
            return Judgement("uncertain", 0.0, "judge circuit open")
        self.calls += 1
        body = json.dumps(
            {
                "rule": request.rule_id,
                "rule_title": request.rule_title,
                "rubric": rubric(request.rule_id, self.rubric_dir),
                "turn": request.text,
                "previous_customer_turn": request.context,
            }
        ).encode("utf-8")
        http_request = urllib.request.Request(
            self.url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_s) as response:
                answer = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            self._failures += 1
            if self._failures >= self.failure_limit:
                self._open_until = now + self.cooldown_s
            return Judgement("uncertain", 0.0, "judge unavailable")
        self._failures = 0
        return _parse_answer(answer)


def judge_from_environment() -> Judge:
    url = os.environ.get("VOXASSURE_JUDGE_URL", "").strip()
    if url:
        return HttpJudge(url)
    return HumanQueueJudge()
