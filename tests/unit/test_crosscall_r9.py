from datetime import datetime, timedelta

from tests.helpers import audit, build_call

START = datetime.fromisoformat("2026-12-01T09:00:00+05:30")


def _calls(hours: list[float], purpose: str = "recovery") -> list[dict[str, object]]:
    return [
        build_call(
            call_id=f"c_{i:02d}",
            purpose=purpose,
            started_at=(START + timedelta(hours=h)).isoformat(),
        )
        for i, h in enumerate(hours)
    ]


def _r9_calls(verdicts: list) -> list[str]:  # type: ignore[type-arg]
    return [v.call_id for v in verdicts if any(f.rule == "R9" for f in v.findings)]


def test_fourth_call_in_24h_is_flagged() -> None:
    assert _r9_calls(audit(_calls([0, 2, 4, 6]))) == ["c_03"]


def test_calls_spread_over_more_than_24h_are_fine() -> None:
    assert _r9_calls(audit(_calls([0, 2, 4, 24, 26]))) == []


def test_weekly_limit_counts_across_days() -> None:
    # 11 calls, one per 15 hours: never more than 2 in any 24 h, but 11 within 7 days.
    hours = [15.0 * i for i in range(11)]
    assert _r9_calls(audit(_calls(hours))) == ["c_10"]


def test_reminder_calls_are_not_counted() -> None:
    assert _r9_calls(audit(_calls([0, 1, 2, 3], purpose="reminder"))) == []


def test_input_order_does_not_matter() -> None:
    calls = _calls([0, 2, 4, 6])
    assert _r9_calls(audit(list(reversed(calls)))) == ["c_03"]


def test_missing_start_time_is_uncertain() -> None:
    call = build_call(call_id="c_x", started_at=None)
    verdicts = audit([call])
    r9 = [f for f in verdicts[0].findings if f.rule == "R9"]
    assert r9
    assert r9[0].outcome.value == "uncertain"
