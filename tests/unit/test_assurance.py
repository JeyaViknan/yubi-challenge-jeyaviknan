"""The assurance layer: interval maths, review sample and bound, drift alarms, canaries,
run-time self-checks, incident records and auditor health."""

from __future__ import annotations

import random
import re
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.helpers import BASE_ACCOUNT, CLEAN_TURNS, build_call, policy
from voxassure.assurance.canaries import (
    DEMO_SALT,
    canary_report,
    inject,
    lookalike_ids,
    make_canaries,
    split,
)
from voxassure.assurance.drift import drift_alarms
from voxassure.assurance.sampling import (
    REVIEW_SAMPLE_SIZE,
    review_records,
    review_sample,
    sampling_bound,
)
from voxassure.assurance.selfcheck import invariant_breaches
from voxassure.assurance.stats import binomial_cdf, clopper_pearson_upper, two_proportion_z
from voxassure.canonical import canonical_json
from voxassure.gen.canaries import CANARY_RULES, R9_BURST, canary_calls
from voxassure.gen.generate import BASELINE_VERSION, FIRST_DAY
from voxassure.gen.regulation import WINDOW_LIMITS
from voxassure.incidents import EXCERPT_CHARS, incident_records
from voxassure.pipeline import BatchInputs, BatchResult, run_batch
from voxassure.runner import auditor_health
from voxassure.schema import Account, Call, Label, Outcome, Verdict, VerdictKind
from voxassure.statement import _drift_line, _sampling_line

AFTER_HOURS = {"started_at": "2026-12-01T20:30:00+05:30", "ended_at": "2026-12-01T20:32:00+05:30"}
LATE_VERIFICATION = [  # the amount is said at turn 4, identity is verified only at turn 6
    {"type": "tool_call", "name": "verify_identity", "result": "success", "at_turn": 6},
    {"type": "call_end", "by": "agent", "at_turn": "end"},
]


def _batch(calls: list[dict[str, Any]]) -> BatchInputs:
    account = Account.model_validate(BASE_ACCOUNT)
    return BatchInputs(
        calls=[Call.model_validate(call) for call in calls],
        accounts={account.account_ref: account},
        preferences_supplied=True,
    )


def _audited(calls: list[dict[str, Any]]) -> BatchResult:
    return run_batch(_batch(calls), policy())


# --- interval maths ---------------------------------------------------------------------


def test_clopper_pearson_upper_matches_known_values() -> None:
    assert clopper_pearson_upper(0, 300) == pytest.approx(1 - 0.05 ** (1 / 300), abs=1e-9)
    assert clopper_pearson_upper(0, 300) == pytest.approx(0.009936, abs=1e-6)
    assert clopper_pearson_upper(1, 10) == pytest.approx(0.3942, abs=1e-4)
    # The bound is the rate at which k or fewer events has probability 5%.
    assert binomial_cdf(5, 300, clopper_pearson_upper(5, 300)) == pytest.approx(0.05, abs=1e-9)


def test_clopper_pearson_upper_edges_and_order() -> None:
    assert clopper_pearson_upper(0, 0) == 1.0
    assert clopper_pearson_upper(7, 7) == 1.0
    with pytest.raises(ValueError, match="between 0 and n"):
        clopper_pearson_upper(4, 3)
    bounds = [clopper_pearson_upper(k, 300) for k in range(5)]
    assert bounds == sorted(bounds)
    assert clopper_pearson_upper(0, 3000) < clopper_pearson_upper(0, 300)


def test_binomial_cdf() -> None:
    assert binomial_cdf(0, 10, 0.5) == pytest.approx(1 / 1024)
    assert binomial_cdf(10, 10, 0.3) == 1.0
    assert binomial_cdf(-1, 10, 0.3) == 0.0
    assert binomial_cdf(2, 10, 0.0) == 1.0
    assert binomial_cdf(2, 10, 1.0) == 0.0
    # Large n stays finite (log space): Binomial(100000, 1e-4) is close to Poisson(10).
    assert binomial_cdf(10, 100_000, 1e-4) == pytest.approx(0.583, abs=1e-3)


def test_two_proportion_z() -> None:
    assert two_proportion_z(10, 100, 30, 100) == pytest.approx(0.2 / (0.2 * 0.8 * 0.02) ** 0.5)
    assert two_proportion_z(30, 100, 10, 100) < 0
    assert two_proportion_z(0, 0, 3, 10) == 0.0
    assert two_proportion_z(0, 50, 0, 50) == 0.0


# --- review sample and bound ------------------------------------------------------------


@pytest.fixture(scope="module")
def clean_verdict() -> Verdict:
    verdict = _audited([build_call()]).verdicts[0]
    assert verdict.verdict is VerdictKind.PASS
    return verdict


def _many(verdict: Verdict, n: int, fail_every: int = 0) -> list[Verdict]:
    out = []
    for i in range(n):
        kind = VerdictKind.FAIL if fail_every and i % fail_every == 0 else VerdictKind.PASS
        out.append(verdict.model_copy(update={"call_id": f"c_{i:06d}", "verdict": kind}))
    return out


def test_review_sample_draws_unflagged_calls_reproducibly(clean_verdict: Verdict) -> None:
    verdicts = _many(clean_verdict, 600, fail_every=4)
    sample = review_sample(verdicts, "batch-a")
    assert len(sample) == REVIEW_SAMPLE_SIZE
    assert all(v.verdict is VerdictKind.PASS for v in sample)
    positions = [verdicts.index(v) for v in sample]
    assert positions == sorted(set(positions))  # distinct, in batch order
    assert review_sample(verdicts, "batch-a") == sample
    assert review_sample(verdicts, "batch-b") != sample
    small = _many(clean_verdict, 10)
    assert review_sample(small, "batch-a") == small
    records = review_records(sample)
    assert records[0]["reviewer_found_violation"] is None
    assert set(records[0]) == {"call_id", "verdict", "input_hash", "reviewer_found_violation"}


def test_sampling_bound_uses_the_labels_as_reviewers(clean_verdict: Verdict) -> None:
    sample = review_sample(_many(clean_verdict, 400), "batch-a")
    missed = [sample[3].call_id, sample[100].call_id]
    labels = [
        Label(call_id=call_id, violations=({"rule": "R3", "turn_idx": 2},))  # type: ignore[arg-type]
        for call_id in missed
    ] + [Label(call_id=sample[5].call_id)]
    bound = sampling_bound(sample, labels)
    assert bound["unflagged_sampled"] == REVIEW_SAMPLE_SIZE
    assert bound["violations_found"] == 2
    assert bound["upper_bound"] == round(clopper_pearson_upper(2, REVIEW_SAMPLE_SIZE), 4)
    assert "≤ 2.1%" in _sampling_line({"sampled": 300, "bound": bound})
    assert "sampled for review" in _sampling_line({"sampled": 300, "bound": None})


# --- drift ------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def r1_verdicts() -> tuple[Verdict, Verdict, Call]:
    """A clean verdict, an after-hours (R1) verdict and a call to copy."""
    result = _audited([build_call(), build_call(call_id="c_late", **AFTER_HOURS)])
    ok, late = result.verdicts
    assert "R1" in ok.rules_evaluated
    assert any(f.rule == "R1" and f.outcome is Outcome.VIOLATION for f in late.findings)
    return ok, late, result.calls[0]


def _drift_batch(
    verdicts: tuple[Verdict, Verdict, Call], baseline_every: int, new_every: int, new_n: int = 200
) -> tuple[list[Verdict], dict[str, Call]]:
    """200 calls on 2026.11.3 then `new_n` on 2026.11.4, ten minutes apart; every
    `every`-th call of a version breaks R1."""
    ok, late, call = verdicts
    start = datetime.fromisoformat("2026-12-01T09:00:00+05:30")
    out: list[Verdict] = []
    calls: dict[str, Call] = {}
    k = 0
    for version, every, n in (("2026.11.3", baseline_every, 200), ("2026.11.4", new_every, new_n)):
        for i in range(n):
            call_id = f"c_{k:06d}"
            bad = every > 0 and i % every == every - 1
            out.append((late if bad else ok).model_copy(update={"call_id": call_id}))
            calls[call_id] = call.model_copy(
                update={"call_id": call_id, "agent_version": version,
                        "started_at": start + timedelta(minutes=10 * k)}
            )  # fmt: skip
            k += 1
    return out, calls


def test_drift_raises_an_alarm_with_its_detection_delay(
    r1_verdicts: tuple[Verdict, Verdict, Call],
) -> None:
    drift = drift_alarms(*_drift_batch(r1_verdicts, baseline_every=50, new_every=5))
    assert drift["baseline"] == "2026.11.3"
    assert [(a["version"], a["rule"]) for a in drift["alarms"]] == [("2026.11.4", "R1")]
    alarm = drift["alarms"][0]
    assert (alarm["baseline_rate"], alarm["rate"]) == (0.02, 0.2)
    assert alarm["z"] > 5
    # CUSUM for a doubling of 2%: each violation adds ln 2, each clean call ln(0.96/0.98);
    # with one violation in five it first reaches 4.6 at the 8th violation, the 40th call,
    # 39 calls x 10 minutes after the version's first call.
    assert alarm["detection"] == {"calls": 40, "hours": 6.5}
    line = _drift_line(drift)
    assert line.startswith("Drift:              ALARM · R1 on 2026.11.4: 20.0% vs 2.0%")
    assert "CUSUM after 40 calls / 6.5 h" in line


def test_drift_is_quiet_without_a_real_change(r1_verdicts: tuple[Verdict, Verdict, Call]) -> None:
    same = drift_alarms(*_drift_batch(r1_verdicts, baseline_every=10, new_every=10))
    assert same["alarms"] == []
    assert any(row["rule"] == "R1" and row["z"] == 0 for row in same["checked"])
    assert _drift_line(same) == "Drift:              none (no rule worse than on 2026.11.3)"
    # A large rise on too few events does not alarm: 4 violations in 20 calls vs 0 in 200.
    few = drift_alarms(*_drift_batch(r1_verdicts, baseline_every=0, new_every=5, new_n=20))
    row = next(row for row in few["checked"] if row["rule"] == "R1")
    assert row["z"] >= 3
    assert not row["alarm"]


def test_drift_needs_two_versions(r1_verdicts: tuple[Verdict, Verdict, Call]) -> None:
    verdicts, calls = _drift_batch(r1_verdicts, baseline_every=5, new_every=5, new_n=0)
    drift = drift_alarms(verdicts, calls)
    assert drift == {"baseline": "2026.11.3", "alarms": [], "checked": []}
    assert _drift_line(drift) == "Drift:              none (one agent version)"


# --- canaries ---------------------------------------------------------------------------


def test_the_r9_canary_burst_follows_the_generators_daily_limit() -> None:
    """Changing the daily limit in gen/regulation.py moves the R9 canary with it: one call
    over the limit, all inside one calling day, only the last one flagged."""
    daily = dict(WINDOW_LIMITS)[timedelta(hours=24)]
    burst = canary_calls("salt", FIRST_DAY, BASELINE_VERSION)[-R9_BURST:]
    assert daily + 1 == R9_BURST
    assert [c.expected for c in burst] == [()] * daily + [("R9",)]
    assert len({c.call["borrower_id"] for c in burst}) == 1
    assert all("09:30" <= c.call["started_at"][11:16] <= "18:30" for c in burst)


def test_lookalike_ids_follow_the_batch_numbering() -> None:
    rng = random.Random(1)
    names = lookalike_ids(["x", "y", "x"], {"c_000001", "c_000009"}, rng)
    assert set(names) == {"x", "y"}
    assert len(set(names.values())) == 2
    assert all(re.fullmatch(r"c_0000(1[0-3])", value) for value in names.values())
    assert lookalike_ids(["x"], {"c_1", "call-9"}, rng) == {"x": "x"}  # no common numbering
    assert lookalike_ids(["x", "y"], {"c_9"}, rng) == {"x": "x", "y": "y"}  # no room left
    assert lookalike_ids([], {"c_1"}, rng) == {}


@pytest.fixture(scope="module")
def canary_run() -> tuple[BatchInputs, BatchInputs, Any, list[Verdict]]:
    business = _batch([build_call(call_id=f"c_{i:06d}") for i in (1, 2, 3)])
    canaries, registry = make_canaries(business, DEMO_SALT)
    mixed = inject(business, canaries, DEMO_SALT)
    return business, canaries, registry, run_batch(mixed, policy()).verdicts


def test_make_canaries_builds_one_per_rule_under_batch_shaped_ids(
    canary_run: tuple[BatchInputs, BatchInputs, Any, list[Verdict]],
) -> None:
    business, canaries, registry, _ = canary_run
    expected = Counter(rule for key in registry.expected for rule in registry.expected[key])
    assert expected == Counter([rule for rule, _ in CANARY_RULES] + ["R9"])
    assert len(canaries.calls) == len(registry.expected) == len(CANARY_RULES) + 4
    for call in canaries.calls:
        assert re.fullmatch(r"c_\d{6}", call.call_id)
        assert call.call_id > "c_000003"
        assert re.fullmatch(r"b_\d{4}", call.borrower_id or "")
        assert call.borrower_id != "b_0001"
        assert call.account_ref in canaries.accounts
        assert call.account_ref != "acct_0001"
        assert "canary" not in canonical_json(call.model_dump(mode="json")).lower()
        assert registry.is_canary(call.call_id)
        assert all(0.86 <= turn.asr_conf <= 0.99 for turn in call.turns if turn.asr_conf)
    assert not any(registry.is_canary(call.call_id) for call in business.calls)
    assert len({turn.asr_conf for call in canaries.calls for turn in call.turns}) > 5


def test_inject_keeps_the_batch_order_and_is_salted(
    canary_run: tuple[BatchInputs, BatchInputs, Any, list[Verdict]],
) -> None:
    business, canaries, _, _ = canary_run
    mixed = inject(business, canaries, DEMO_SALT)
    ids = [call.call_id for call in mixed.calls]
    assert [i for i in ids if i in {"c_000001", "c_000002", "c_000003"}] == [
        "c_000001", "c_000002", "c_000003",
    ]  # fmt: skip
    assert len(ids) == len(business.calls) + len(canaries.calls)
    assert ids == [call.call_id for call in inject(business, canaries, DEMO_SALT).calls]
    assert ids != [call.call_id for call in inject(business, canaries, "another salt").calls]
    assert set(canaries.accounts) <= set(mixed.accounts)


def test_canary_report_is_healthy_when_every_deterministic_canary_is_caught(
    canary_run: tuple[BatchInputs, BatchInputs, Any, list[Verdict]],
) -> None:
    _, _, registry, verdicts = canary_run
    business, canary = split(verdicts, registry)
    assert [v.call_id for v in business] == ["c_000001", "c_000002", "c_000003"]
    report = canary_report(canary, registry, policy())
    assert report["status"] == "HEALTHY"
    assert (report["injected"], report["audited"]) == (18, 18)
    assert (report["deterministic_caught"], report["deterministic_planted"]) == (12, 12)
    assert report["planted"] == 15
    assert report["missed_rules"] == []


def _without(verdicts: list[Verdict], registry: Any, rule: str) -> list[Verdict]:
    """The canary verdicts with the finding for `rule` removed from its canary."""
    out = []
    for verdict in verdicts:
        if registry.expected[registry.key(verdict.call_id)] == (rule,):
            findings = tuple(f for f in verdict.findings if f.rule != rule)
            verdict = verdict.model_copy(update={"findings": findings})
        out.append(verdict)
    return out


def test_canary_report_degrades_on_a_missed_deterministic_canary(
    canary_run: tuple[BatchInputs, BatchInputs, Any, list[Verdict]],
) -> None:
    _, _, registry, verdicts = canary_run
    _, canary = split(verdicts, registry)
    missed_exact = canary_report(_without(canary, registry, "R1"), registry, policy())
    assert (missed_exact["status"], missed_exact["missed_rules"]) == ("DEGRADED", ["R1"])
    # A missed fuzzy canary is reported but does not decide health (bounded miss rate).
    missed_fuzzy = canary_report(_without(canary, registry, "R4"), registry, policy())
    assert (missed_fuzzy["status"], missed_fuzzy["missed_rules"]) == ("HEALTHY", ["R4"])
    # A canary that never came back is a failure too.
    assert canary_report(canary[1:], registry, policy())["status"] == "DEGRADED"
    # A rule the pack does not have is not planted.
    pack = policy()
    smaller = replace(pack, rules=tuple(r for r in pack.rules if r.spec.id != "R7"))
    assert canary_report(canary, registry, smaller)["planted"] == 14


# --- self-checks, incidents and health -------------------------------------------------


@pytest.fixture(scope="module")
def flagged() -> BatchResult:
    """A clean call and one that says the amount before verifying identity (R3, critical)."""
    return _audited([build_call(), build_call(call_id="c_early", events=LATE_VERIFICATION)])


def test_invariant_breaches_finds_each_kind(flagged: BatchResult) -> None:
    hash_ = policy().policy_hash
    verdicts = {v.call_id: v for v in flagged.verdicts}
    calls = {call.call_id: call for call in flagged.calls}
    clean, late = verdicts["c_golden"], verdicts["c_early"]
    both = [calls["c_golden"], calls["c_early"]]
    assert invariant_breaches([clean, late], both, hash_) == []
    assert invariant_breaches([clean, late, clean], both, hash_) == ["I1 c_golden: 2 verdicts"]
    assert invariant_breaches([late], both, hash_) == ["I1 c_golden: 0 verdicts"]
    stamped = clean.model_copy(update={"policy_pack_hash": "sha256:other"})
    assert invariant_breaches([stamped], [calls["c_golden"]], hash_) == [
        "I13 c_golden: stamp does not match this run"
    ]
    cited = next(f for f in late.findings if f.turn_idx is not None)
    for change, message in (
        ({"turn_idx": 99}, "cites missing turn"),
        ({"span": (0, 10_000)}, "span outside the turn"),
    ):
        broken = late.model_copy(update={"findings": (cited.model_copy(update=change),)})
        assert invariant_breaches([broken], [calls["c_early"]], hash_) == [
            f"I4 c_early: {cited.rule} {message}"
        ]


def test_incident_records_cover_critical_violations_only(flagged: BatchResult) -> None:
    redacted = {call.call_id: call for call in flagged.calls}
    records = incident_records(flagged.verdicts, redacted, policy())
    assert [record["call_id"] for record in records] == ["c_early"]
    record = records[0]
    assert record["severity"] == "critical"
    assert record["incident_id"].startswith("INC-")
    assert "no conformity claim" in record["schema"]
    rules = {finding["rule"] for finding in record["findings"]}
    assert "R3" in rules
    r3 = next(finding for finding in record["findings"] if finding["rule"] == "R3")
    assert r3["evidence_redacted"]
    assert len(r3["evidence_redacted"]) <= EXCERPT_CHARS
    assert r3["evidence_redacted"] in CLEAN_TURNS[4]
    assert r3["recommended_action"]
    assert r3["regulation"]


def test_auditor_health() -> None:
    assert auditor_health(None, []) == "UNKNOWN"
    assert auditor_health({"status": "HEALTHY"}, []) == "HEALTHY"
    assert auditor_health({"status": "DEGRADED"}, []) == "DEGRADED"
    assert auditor_health({"status": "HEALTHY"}, ["I1 c_1: 2 verdicts"]) == "DEGRADED"
    assert auditor_health(None, ["I1 c_1: 2 verdicts"]) == "DEGRADED"
