# T3 judge rubrics

One rubric per fuzzy rule. `HttpJudge` sends the rubric with every request, so the
endpoint can be any service that applies a written rubric to a short text and answers
in the strict JSON schema below. Nothing is sent unless `VOXASSURE_JUDGE_URL` is set;
the default T3 is the human review queue.

Request (POST, JSON):

    {"rule": "R4", "rule_title": "...", "rubric": "<contents of R4.md>",
     "turn": "<agent turn, PII already redacted>",
     "previous_customer_turn": "<customer turn, PII already redacted>"}

Response (JSON, anything else is treated as "uncertain"):

    {"decision": "violation" | "clear", "confidence": <number 0..1>, "reason": "<= 200 chars"}

A timeout, an HTTP error, an invalid answer or an open circuit breaker makes the turn
UNCERTAIN, so the call is escalated to a human. The judge can never make a call pass
that the cascade could not clear on its own.
