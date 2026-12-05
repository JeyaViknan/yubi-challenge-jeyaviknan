"""The 10x projection: what 1M calls a day would need, from measured per-call numbers.

Inputs are measured (CPU per call, escalation share, judge tokens per call, hash-chain
rate, peak memory of a 100k-call batch). Assumptions are stated in the output and kept in
the constants below, so a reader can redo the arithmetic with their own values.
"""

from __future__ import annotations

import math
from typing import Any

SECONDS_PER_DAY = 86_400
CALLING_HOURS = 11  # R1 allows calls 08:00-19:00, so the day's calls arrive in 11 hours
MINUTES_PER_REVIEW = 4.0  # one escalated call: read the flagged turns, decide, note
REVIEW_HOURS_PER_REVIEWER = 6.0  # productive review hours in one reviewer's day
CORE_HEADROOM = 2.0  # provision twice the peak need (bursts, retries, re-runs)
SAMPLED_REVIEWS_PER_BATCH = 300  # the unflagged-call sample, independent of volume


def _scale(calls_per_day: int, measured: dict[str, float]) -> dict[str, Any]:
    average = calls_per_day / SECONDS_PER_DAY
    peak = calls_per_day / (CALLING_HOURS * 3600)
    cpu_s = measured["cpu_ms_per_call"] / 1000
    escalations = calls_per_day * measured["escalated_share"]
    review_hours = (escalations + SAMPLED_REVIEWS_PER_BATCH) * MINUTES_PER_REVIEW / 60
    chain_records = calls_per_day + 3  # run_start, canary_check, run_end
    return {
        "calls_per_day": calls_per_day,
        "average_calls_per_s": round(average, 2),
        "peak_calls_per_s": round(peak, 2),
        "cores_average": round(average * cpu_s, 2),
        "cores_peak": round(peak * cpu_s, 2),
        "cores_provisioned": max(1, math.ceil(peak * cpu_s * CORE_HEADROOM)),
        "one_batch_wall_s": round(calls_per_day / measured["day_calls_per_s"]),
        "escalations_per_day": round(escalations),
        "judge_tokens_per_day": round(calls_per_day * measured["judge_tokens_per_call"]),
        "review_hours_per_day": round(review_hours),
        "reviewers_needed": math.ceil(review_hours / REVIEW_HOURS_PER_REVIEWER),
        "hash_chain_s_per_day": round(chain_records / measured["chain_records_per_s"], 1),
        "one_batch_peak_rss_gib": round(
            (measured["rss_base_mib"] + measured["rss_mib_per_1k_calls"] * calls_per_day / 1000)
            / 1024,
            1,
        ),
    }


def projection(measured: dict[str, float]) -> dict[str, Any]:
    """Today (100k calls/day) next to 10x (1M), with the bottlenecks in the order they bind.

    `measured` keys: cpu_ms_per_call, day_calls_per_s (wall clock, the measured day's
    workers), escalated_share, judge_tokens_per_call, chain_records_per_s, rss_base_mib
    (after loading the policy) and rss_mib_per_1k_calls."""
    today, tenfold = _scale(100_000, measured), _scale(1_000_000, measured)
    return {
        "measured": measured,
        "assumptions": {
            "calling_hours": f"{CALLING_HOURS} h (08:00-19:00, rule R1); peak = calls / 11 h",
            "minutes_per_review": MINUTES_PER_REVIEW,
            "review_hours_per_reviewer_day": REVIEW_HOURS_PER_REVIEWER,
            "core_headroom": CORE_HEADROOM,
            "sampled_reviews_per_batch": SAMPLED_REVIEWS_PER_BATCH,
            "escalation_share": "measured on the generated mix, which plants far more "
            "violations and held-out phrasing than a real day; treat it as an upper bound",
            "judge_tokens": "characters / 4 proxy, measured per escalated turn",
            "memory": "batch mode holds the whole batch in memory: peak RSS = the RSS after "
            "loading the policy + the RSS per call measured on the largest batch, times the "
            "calls. Per-call memory rises with batch size (17 MiB per 1k calls at 10k, 29 at "
            "20k in single-batch probes), so this linear figure is likely an underestimate",
        },
        "today": today,
        "tenfold": tenfold,
        "bottlenecks": [
            {
                "what": "human review capacity (T3 default is the human queue)",
                "at_10x": f"{tenfold['review_hours_per_day']:,} review hours/day, "
                f"{tenfold['reviewers_needed']:,} reviewers",
                "remediation": "batch the T3 band through the LLM judge and send people only "
                "what it escalates; tighten T2 (more calibration data, per-rule alpha from the "
                "cost-recall curve) so fewer turns reach the band",
            },
            {
                "what": "T3 judge cost",
                "at_10x": f"{tenfold['judge_tokens_per_day']:,} judge tokens/day (estimate)",
                "remediation": "batch requests, cache by turn-text hash, shorter rubric "
                "prompts; the tighter T2 above cuts requests at the source",
            },
            {
                "what": "batch memory (one process holds the whole day)",
                "at_10x": f"about {tenfold['one_batch_peak_rss_gib']} GiB for a one-batch day",
                "remediation": "stream: Kafka topics partitioned by borrower_id, per-borrower "
                "cross-call state (R9 windows) in Redis, horizontal workers per partition",
            },
            {
                "what": "the single sequential hash chain",
                "at_10x": f"{tenfold['hash_chain_s_per_day']} s of hashing a day: cheap, but "
                "one writer orders every record, so it cannot be spread across machines",
                "remediation": "one chain per partition, anchored by a periodic Merkle root "
                "over the partition heads",
            },
        ],
        "not_a_bottleneck": f"CPU: {tenfold['cores_peak']} cores at the calling-hours peak "
        f"({tenfold['cores_provisioned']} provisioned with {CORE_HEADROOM:g}x headroom)",
    }
