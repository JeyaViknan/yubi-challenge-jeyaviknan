**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification<br>
**Candidate Name:** Jeyaviknan SR<br>
**Institution & Roll Identifier:** Vellore Institute of Technology, Chennai · 23BCE1766<br>
**GitHub Repository Link:** https://github.com/JeyaViknan/yubi-challenge-jeyaviknan<br>
**Target Commit Hash:** set at code freeze

## 1. Problem Definition

A lender's AI voice agents make 100,000 recovery calls a day under the RBI recovery-conduct directions (Section L, effective 1 January 2027). At 1.16 calls/s, throughput is easy. The hard part is proving daily that no critical violation slipped through, affordably, with an auditor that is itself checked.

## 2. Solution Approach with use case

1. Calls arrive as JSONL, CSV or plain text.
2. The inline guard blocks violating agent lines before they are spoken, suggesting a rewording.
3. The post-call audit returns PASS, FAIL or ESCALATE; each finding cites rule, turn and RBI paragraph.
4. The compliance officer reviews the assurance statement and evidence in `report.html`.
5. Undecidable turns go to the review queue.
6. A drift alarm tells the agent team which version regressed on which rule.
7. Critical violations go to `out/incidents/`.

Trade-offs: exact rules before models (deterministic, explainable); fail closed (recall over precision); human review by default, LLM reviewer optional, no network needed.

## 3. User Interface Design

One offline `report.html` (CSP `default-src 'none'`, redacted transcripts): Overview, Rules, Calls (conversation view with guard replay), Integrity, Detection. The guard is a Python API; the CLI offers `run`, `explain` and `verify-log`.

## 4. System Architecture & Technical Approach

Each rule is a temporal property over a call's turns and events (precedence, bounded response, absence after a trigger, first turn, windowed count), compiled from YAML into a finite-state monitor: one pass, O(turns). Facts come from a cue lexicon (English, Hindi-English, Tamil-English) and a number normaliser (lakh and crore, Hindi and Tamil number words, dates) checked against the account record.

Judgement rules (R4, R5b, R6): cue words → NumPy TF-IDF + logistic regression with split-conformal thresholds (α = 0.05) → reviewer for the uncertain band. Deterministic, no GPU, 3.8 ms CPU per call.

Forked workers partition by sha256(borrower_id), keeping cross-call state (R9) local and output byte-identical at any width. Assurance: blind canaries, a Clopper–Pearson bound on sampled passed calls, z-test plus CUSUM drift per agent version, and a SHA-256 hash-chained log.

## 5. Invariants, Concurrency & Edge Conditions

Thirteen invariants each have a named test, linked in the README, including:
- I1: exactly-once auditing
- I2: byte determinism
- I3: fail closed (low ASR confidence, missing events, an unknown purpose or a failing reviewer never yield PASS)
- I5: PII containment
- I6/I8: order independence and monotonicity (Hypothesis)
- I7: tampering located to the line
- I9: guard–audit agreement (differential test)
- I11/I12: labels and canaries invisible to the auditor

Tests target code-mixed amounts ("dedh lakh", "pannendu aayiram"), PII split across turns, prompt injection, negated threats, overlapping speech, malformed or out-of-order records, and seven red-team families never used for tuning.

## 6. Empirical Benchmarks & Performance Metrics

Apple M2, 8 cores, 8 GiB, macOS, Python 3.12.14, no Docker, seed 20261205. Synthetic data; held-out and red-team families are evaluation-only. Caught = FAIL or ESCALATE.

| Measure | Result |
|:--|:--|
| Caught, exact / judgement rules: familiar · unseen · red-team | 99.8/100.0% · 84.0/100.0% · 81.2/98.9% |
| FAIL precision, exact rules: familiar · unseen | 99.5% · 29.5% |
| Canaries | 15/15 caught |
| Violations hidden in passed calls | ≤ 3.5% (95% Clopper–Pearson, n = 300, k = 5) |
| Drift | R3 on 2026.11.4: 7.1% → 17.7%, z = 7.16, alarm after 86 calls |
| Red-team evasion | 17.7% (154/868) |
| 100,000-call day | 137.7 s, 726.5 calls/s, 4 workers, peak RSS 1,192 MiB |
| 1/2/4 workers, 3,000 calls | 8.54/5.50/3.99 s, identical bytes |
| Guard latency | p50 167 µs, p99 344 µs (114,016 checks) |

## 7. Trade-Off Analysis & Scalability Limits

- **Recall over precision:** unfamiliar wording of required phrases fails clean calls (exact-rule precision 29.5% on unseen phrasing). Remedy: grow the lexicon from reviewed escalations; per-rule α from the cost–recall curve.
- **At 10×:** review is the bottleneck: about 6,667 hours/day (1,112 reviewers) on our violation-heavy mix, or about 92M LLM tokens/day. A one-batch day needs about 36 GiB; the log has one writer.
- **Remediation:** Kafka partitioned by borrower_id, R9 windows in Redis, per-partition hash chains under a daily Merkle root, LLM reviewer on the band with humans on its escalations.
- **Exchangeability:** conformal bounds assume it; drift alarms and canaries watch for it breaking.

## 8. AI Assistance Audit Log

Tool: Claude Code (Anthropic; Claude Opus 5.5) for design, code, tests and documentation. I reviewed and tested every change and logged 20 flawed outputs.

Incident: canaries were distinguishable. The first version named them by salted hash (`c_3fa9e01b2c`) while real calls are numbered (`c_000001`), and set every canary turn's ASR confidence to 0.97, so a broken auditor could still look healthy. Found while writing the I12 runtime test, by placing a canary beside a real record. Fix: renumber canaries into the batch's sequence and draw ASR confidence from the clean range. The fix first reused real borrower ids (inheriting their preferences); caught in review.
