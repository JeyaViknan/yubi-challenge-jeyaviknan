"""I1 - each call_id is audited exactly once; duplicates and replays are idempotent, and a
conflicting redelivery is escalated, never silently overwritten."""

import copy

from tests.helpers import audit, build_call
from voxassure.ingest import ingest
from voxassure.schema import Call, VerdictKind


def test_inv_i01_duplicate_delivery_is_idempotent() -> None:
    call = build_call(call_id="c_dup")
    verdicts = audit([call, copy.deepcopy(call), copy.deepcopy(call)])
    assert [v.call_id for v in verdicts] == ["c_dup"]
    assert verdicts[0].verdict is VerdictKind.PASS


def test_inv_i01_reordered_turns_count_as_the_same_delivery() -> None:
    call = build_call(call_id="c_dup")
    shuffled = copy.deepcopy(call)
    shuffled["turns"] = list(reversed(shuffled["turns"]))
    result = ingest([Call.model_validate(call), Call.model_validate(shuffled)])
    assert len(result.calls) == 1
    assert result.duplicates == 1
    assert result.conflicts == []


def test_inv_i01_replay_from_an_earlier_batch_is_skipped() -> None:
    call = Call.model_validate(build_call(call_id="c_old"))
    first = ingest([call])
    second = ingest([call], seen=first.hashes)
    assert [c.call_id for c in first.calls] == ["c_old"]
    assert second.calls == []
    assert second.replays == 1


def test_inv_i01_conflicting_content_escalates() -> None:
    original = build_call(call_id="c_x")
    altered = build_call(call_id="c_x", started_at="2026-12-01T11:00:00+05:30")
    verdicts = audit([original, altered])
    assert len(verdicts) == 1
    assert verdicts[0].verdict is VerdictKind.ESCALATE
    assert "SYS-CONFLICT" in {f.rule for f in verdicts[0].findings}


def test_inv_i01_conflict_resolution_does_not_depend_on_arrival_order() -> None:
    a = build_call(call_id="c_x")
    b = build_call(call_id="c_x", started_at="2026-12-01T11:00:00+05:30")
    assert audit([a, b]) == audit([b, a])


def test_inv_i01_conflict_with_an_earlier_batch_escalates() -> None:
    first = ingest([Call.model_validate(build_call(call_id="c_y"))])
    changed = Call.model_validate(build_call(call_id="c_y", purpose="reminder"))
    second = ingest([changed], seen=first.hashes)
    assert second.conflicts == ["c_y"]
    assert any(issue.startswith("CONFLICT") for issue in second.issues["c_y"])
