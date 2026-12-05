<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/argus-mark-dark.svg"><img src="docs/assets/argus-mark.svg" alt="Argus"></picture></p>

<h1 align="center">Argus</h1>

<p align="center"><b>Compliance assurance for AI voice agents.</b></p>

---

**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification<br>
**Candidate Name:** Jeyaviknan SR<br>
**Institution & Roll Identifier:** Vellore Institute of Technology, Chennai | 23BCE1766<br>
**GitHub Repository Link:** https://github.com/JeyaViknan/yubi-challenge-jeyaviknan<br>
**Target Commit Hash:** `f6b9eaa74a0673a2efbd67be5a2bd1bdc95c1a18` (code freeze; this commit only records it)

---

## 1. Problem Definition

A lender's AI voice agents make 100,000 recovery calls a day under the RBI recovery-conduct directions (Section L, effective 1 January 2027). Throughput is easy at 1.16 calls/s. The hard part is proving daily, and affordably, that no critical violation slipped through, with an auditor that is itself checked.

## 2. Solution Approach with use case

| # | Who | Action |
|:--|:--|:--|
| 1 | Voice platform | Calls arrive as JSONL, CSV or plain text |
| 2 | Inline guard | Blocks a violating line before it is spoken; suggests a rewording |
| 3 | Post-call audit | Returns PASS, FAIL or ESCALATE, citing rule, turn and RBI paragraph |
| 4 | Compliance officer | Reads the assurance statement and evidence (`report.html`) |
| 5 | Reviewer | Decides uncertain turns from the queue |
| 6 | Agent team | Gets a drift alarm naming the regressed version and rule |
| 7 | Incident desk | Receives critical violations in `out/incidents/` |

- **Exact rules before models:** deterministic and explainable.
- **Fail closed:** recall over precision.
- **Offline by default:** human review; an LLM reviewer is optional.

## 3. User Interface Design

<table><tr><td><img src="docs/assets/overview.png" alt="Overview page"></td><td><img src="docs/assets/calls-guard-replay.png" alt="Calls page, guard replay"></td></tr></table>

One offline `report.html` (CSP `default-src 'none'`, redacted transcripts; [live copy](https://jeyaviknan.github.io/yubi-challenge-jeyaviknan/)) with five pages: **Overview**, **Rules**, **Calls** (conversation view, guard replay), **Integrity** and **Detection**. The guard is a Python API; the CLI offers `run`, `explain` and `verify-log`.

## 4. System Architecture & Technical Approach

Each rule is a temporal property over a call's turns and events.

| | Choice | Why |
|:--|:--|:--|
| **Exact rules (12)** | Finite-state monitors compiled from YAML: precedence, bounded response, absence after a trigger, first turn, windowed count | One pass, O(turns), deterministic |
| **Facts** | Cue lexicon (English, Hindi-English, Tamil-English); number normaliser (lakh, crore, Hindi and Tamil number words, dates) | Amounts checked against the account record |
| **Judgement rules (R4, R5b, R6)** | Cue words → NumPy TF-IDF + logistic regression → split-conformal thresholds (α = 0.05) → reviewer | No GPU, 3.8 ms CPU per call |
| **Parallelism** | Forked workers partitioned by sha256(borrower_id) | Cross-call state (R9) stays local; identical bytes at any width |
| **Assurance** | Blind canaries, Clopper–Pearson bound on sampled passed calls, z-test + CUSUM drift per agent version, SHA-256 hash-chained log | Self-checked every batch |

## 5. Invariants, Concurrency & Edge Conditions

Thirteen invariants, each with a named test (see README), include:

| | Guarantee |
|:--|:--|
| **I1** | Exactly-once auditing |
| **I2** | Byte-identical outputs |
| **I3** | Uncertainty (low ASR confidence, missing events, unknown purpose, failing reviewer) never yields PASS |
| **I5** | No unredacted personal data in any output |
| **I6, I8** | Order independence and monotonicity (Hypothesis) |
| **I7** | Tampering located to the line |
| **I9** | Guard and audit agree (differential test) |
| **I11, I12** | Labels and canaries invisible to the auditor |

Tests target code-mixed amounts ("dedh lakh", "pannendu aayiram"), PII split across turns, prompt injection, negated threats, overlapping speech, malformed or out-of-order records, and seven red-team families never used for tuning.

## 6. Empirical Benchmarks & Performance Metrics

Apple M2, 8 cores, 8 GiB, macOS, Python 3.12.14, no Docker, seed 20261205. Synthetic data; held-out and red-team families are evaluation-only. Caught = FAIL or ESCALATE.

| Measure | Result |
|:--|:--|
| Caught (exact/judgement rules): familiar, unseen, red-team | 99.8/100.0%, 84.0/100.0%, 81.2/98.9% |
| FAIL precision, exact rules: familiar, unseen | 99.5%, 29.5% |
| Canaries | 15/15 caught |
| Violations hidden in passed calls | ≤ 3.5% (95% Clopper–Pearson, n = 300, k = 5) |
| Drift | R3 on 2026.11.4: 7.1% → 17.7%, z = 7.16, alarm after 86 calls |
| Red-team evasion | 17.7% (154/868) |
| 100,000-call day | 137.7 s, 726.5 calls/s, 4 workers, peak RSS 1,192 MiB |
| 1/2/4 workers, 3,000 calls | 8.54/5.50/3.99 s, identical bytes |
| Guard latency | p50 167 µs, p99 344 µs (114,016 checks) |

## 7. Trade-Off Analysis & Scalability Limits

- **Recall over precision:** unfamiliar wording of required phrases fails clean calls. Remedy: grow the lexicon from reviewed escalations; per-rule α from the cost–recall curve.
- **At 10×:** review is the bottleneck: ~6,667 hours/day (1,112 reviewers) on our violation-heavy mix, or ~92M LLM tokens/day. A one-batch day needs ~36 GiB; the log has one writer.
- **Remediation:** Kafka partitioned by borrower_id, R9 windows in Redis, per-partition hash chains under a daily Merkle root, LLM reviewer on the band with humans on its escalations.
- **Exchangeability:** conformal bounds assume it; drift alarms and canaries watch for it breaking.

## 8. AI Assistance Audit Log

Tool: **Claude Code** (Anthropic; Claude Opus 5.5) for design, code, tests and documentation; I reviewed and tested every change, logging 20 flawed outputs.

| | Incident: canaries were distinguishable |
|:--|:--|
| **Flaw** | Canary ids were salted hashes (`c_3fa9e01b2c`), real ones sequential (`c_000001`), and every canary turn had ASR confidence 0.97: a broken auditor could still look healthy |
| **Found** | Writing the I12 runtime test: a canary placed beside a real record |
| **Fix** | Number canaries in the batch's sequence; draw ASR confidence from the clean range |
| **Second flaw** | The fix first reused real borrower ids, inheriting their preferences; caught in review |
