<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/argus-mark-dark.svg">
    <img src="docs/assets/argus-mark.svg" width="64" height="64" alt="Argus logo">
  </picture>
</p>

<h1 align="center">Argus</h1>

<p align="center">
  <b>Compliance assurance for AI voice agents.</b><br>
  Argus audits every call against a regulation-cited policy, shows the evidence behind each finding,<br>
  and checks that the auditor itself is still working.
</p>

<p align="center">
  <a href="https://github.com/JeyaViknan/yubi-challenge-jeyaviknan/actions/workflows/ci.yml"><img src="https://github.com/JeyaViknan/yubi-challenge-jeyaviknan/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB" alt="Python 3.12">
  <img src="https://img.shields.io/badge/runs-offline-555" alt="Runs offline, no API keys">
  <a href="https://jeyaviknan.github.io/yubi-challenge-jeyaviknan/"><img src="https://img.shields.io/badge/live_report-open-0066cc" alt="Open the live report"></a>
</p>

<p align="center">
  <img src="docs/assets/overview.png" alt="The Argus Overview page for a week of 3,000 recovery calls" width="100%">
  <br><sub>A week of 3,000 loan-recovery calls: the verdict split, the rules that need attention first, and the auditor's own health checks.</sub>
</p>

> **Detection tells you what was caught. Assurance tells you what might have been missed. Argus does both.**

## The problem

Lenders are putting AI voice agents on collection calls, roughly 100,000 calls a day for one lender. The Reserve Bank of India's recovery-conduct directions (effective 1 January 2027) set firm rules for those calls: verify identity before discussing dues, call only within permitted hours, never threaten, never shame a borrower through relatives, state every amount exactly.

Volume is the easy part: 100,000 calls a day is about 1.2 calls per second. The hard parts are:

- **Recall matters more than accuracy.** One missed threat or wrong amount is a regulatory incident.
- **Judgement is expensive.** Sending every call to a language model is slow, costly and hard to explain to an auditor.
- **Nobody checks the checker.** An auditor that silently breaks still reports a clean week.

## How Argus answers it

Argus splits the policy by what can be proven and what has to be judged, then watches itself.

| Layer | Rules | How it works | What you can rely on |
|:--|:--|:--|:--|
| **Proven** | Order, timing and facts: identity before disclosure, recording notice, calling hours, call frequency, amounts against the account record | The policy pack compiles into small state machines that read each call turn by turn | The same call always gets the same answer, with the turn and the RBI paragraph cited |
| **Bounded** | Judgement: threats, misleading consequences, shaming through third parties | Cue words, then a per-rule classifier, then a review band for the uncertain middle | Thresholds are calibrated to a target miss rate (α = 0.05) and measured on phrasing the rules never saw |
| **Watched** | The auditor itself | Known-bad canary calls mixed in blind, a sampled bound on passed calls, drift alarms per agent version, a hash-chained audit log | Every batch reports its own health; a silent failure raises an alarm |

Two principles run through all of it:

- **Fail closed.** A missing input, unreliable speech recognition or an unavailable reviewer sends a call to review. It never becomes a pass.
- **One rule set, two places.** The same compiled rules run offline after the call and inline as a pre-speech guard that stops a violating line before the borrower hears it. A differential test proves the two agree.

## The product

Argus produces one self-contained `report.html`: five pages, no server, no external assets, every transcript redacted. **[Open the live report](https://jeyaviknan.github.io/yubi-challenge-jeyaviknan/)**, rebuilt from the sample data by CI on every push to main.

<p align="center">
  <img src="docs/assets/calls-guard-replay.png" alt="The Calls page replaying a call and stopping on a threatening agent line" width="100%">
  <br><sub><b>Calls.</b> Each call reads as a conversation, with a strip of who spoke when. The replay has stopped on the line the inline guard would have blocked: why, and what the agent should say instead. Findings sit alongside in layers, from a plain sentence down to the detector output.</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/assets/integrity-drift.png" alt="Integrity page: drift alarms per rule between agent versions"></td>
    <td width="50%"><img src="docs/assets/detection-catch-rate.png" alt="Detection page: catch rate by data split and canary results"></td>
  </tr>
  <tr>
    <td><sub><b>Integrity.</b> Drift between agent versions: identity checks got worse on 2026.11.4 (7.1% to 17.7% of calls), flagged after 86 calls.</sub></td>
    <td><sub><b>Detection.</b> How reliably violations are caught on familiar phrasing, unseen phrasing and attacks, beside the canaries checked live on this batch.</sub></td>
  </tr>
</table>

| Page | Use it to |
|:--|:--|
| **Overview** | See what needs action now and whether the audit itself can be trusted |
| **Rules** | Read the 15 rules with their RBI paragraphs, and each rule's coverage and precision by data split |
| **Calls** | Search, read and replay calls; each finding links to its turn and highlighted evidence |
| **Integrity** | Check canaries, run-time invariants, the audit log, the passed-call bound and agent drift |
| **Detection** | Inspect catch rates with confidence bounds, how the cascade decides, calibration, review cost and miss rate |

Every run also prints an assurance statement (excerpt from the sample run):

```text
ARGUS ASSURANCE STATEMENT · batch 2026-11-23..2026-11-29 · 3000 calls · pack rbi-recovery@2027.01 (sha256:caaf5e071d5a…)
Verdicts:           PASS 1447 · FAIL 1227 · ESCALATE 326
Caught by split:    (exact / fuzzy) dev 99.8% / 100.0% · held-out 84.0% / 100.0% · red-team 81.2% / 98.9%
Canaries:           15/15 caught (deterministic rules 12/12) → AUDITOR HEALTHY
Unflagged calls:    true violation rate ≤ 3.5% (one-sided 95% Clopper–Pearson, n=300 sampled, k=5 found)
Drift:              ALARM · R3 on 2026.11.4: 17.7% vs 7.1% on 2026.11.3 (z=7.16, CUSUM after 86 calls / 5.1 h)
Audit log:          3003 records, head 89a8b93d40ef8f69… (check: voxassure verify-log)
```

## How it works

```mermaid
flowchart TB
    pack[("Policy pack: 15 rules,<br/>each citing its RBI paragraph")]
    canary["Canary calls<br/>known violations, mixed in blind"]

    subgraph read["1 · Read"]
        direction LR
        inputs["Transcripts, accounts,<br/>contact preferences"] --> ingest["Validate, de-duplicate,<br/>redact personal data"] --> facts["Facts per turn: cues,<br/>amounts, dates, tool events"]
    end

    subgraph detect["2 · Detect"]
        direction LR
        exact["Exact rules<br/>compiled state machines"]
        cascade["Judgement rules<br/>cue words → classifier → review"]
        window["Across calls<br/>contacts per borrower"]
    end

    subgraph assure["3 · Decide and assure"]
        direction LR
        verdict["Verdict per call<br/>PASS · FAIL · ESCALATE"] --> checks["Self-checks: canaries,<br/>sampled bound, drift"] --> out["Report, statement,<br/>incidents, hash-chained log"]
    end

    canary --> read
    read --> detect --> assure
    pack --> detect
    pack -. same compiled rules .-> guard["Inline guard<br/>checks each agent line<br/>before it is spoken"]
```

- **Policy as code.** [`policies/rbi_recovery_2027.yaml`](policies/rbi_recovery_2027.yaml) declares each rule as a pattern (first turn, precedence, bounded response, absence, window count and others) with its citation; the compiler turns each rule into a monitor that reads the call once, turn by turn.
- **Grounded numbers.** Amounts, dates and rates are read in the forms people actually say them, including lakh and crore, Indian digit grouping and romanised Hindi and Tamil number words, then compared with the account record.
- **A small, explainable classifier.** TF-IDF features and logistic regression written on NumPy, with split-conformal thresholds per rule. No GPU, no network, no API key.
- **Evidence you can verify.** Each verdict is stamped with the policy hash and input hash; the audit log chains every record to the previous one, and `voxassure verify-log` names the first tampered line.
- **Deterministic at any width.** Calls are partitioned by borrower, so 1, 2 and 4 workers write byte-identical outputs.

| Built with | Role |
|:--|:--|
| Python 3.12 | Pipeline, policy compiler, monitors, CLI |
| Pydantic · PyYAML | Strict input and output schemas; the policy pack and cue lexicon |
| NumPy | The classifier, calibration and statistics |
| HTML, CSS and plain JavaScript | The self-contained report, generated by the pipeline |
| pytest · Hypothesis | Invariant, property, metamorphic, differential and adversarial tests |
| Docker | Base image pinned by digest, hash-locked dependencies, runs with no network |

## Results

<!-- results:start (generated by scripts/render_tables.py; do not edit) -->
| Measure | Result | Conditions |
|:--|:--|:--|
| Caught, familiar phrasing | **99.8% exact rules · 100.0% judgement rules** | development families, used to build rules |
| Caught, unseen phrasing | **84.0% exact rules · 100.0% judgement rules** | held-out families, never used to tune |
| Caught, red-team attacks | **81.2% exact rules · 98.9% judgement rules** | seven attack families |
| Canary calls caught | **15 / 15** | known violations mixed blind into the batch |
| Violations hidden in passed calls | **≤ 3.5%** | 95% upper bound, 300 passed calls checked |
| Agent regression detected | **R3 on 2026.11.4 after 86 calls** | 7.1% → 17.7%, z = 7.16 |
| Calls sent to human review | **10.9%** | everything else is decided automatically |
| Throughput | **100,000 calls in 138 s** | 4 workers, 3.8 ms CPU per call |
| Inline guard latency | **p50 167 µs · p99 344 µs** | 114,016 checks |

<sub>Caught = failed or sent to review. Measured on Apple M2 (8 cores, 8 GiB), Python 3.12.14, without Docker; data: the committed 3,000-call sample and a generated 100,000-call day. Regenerate with <code>make bench</code>, then <code>python scripts/render_tables.py</code>.</sub>
<!-- results:end -->

## Run it

**Prerequisites:** Docker and `make`. Nothing else: no API keys, no network access at run time.

```bash
git clone https://github.com/JeyaViknan/yubi-challenge-jeyaviknan.git
cd yubi-challenge-jeyaviknan
make run
```

`make run` builds the image, audits the 3,000-call sample in [`data/sample/`](data/sample), prints the assurance statement, verifies the audit log and reports the total time against a 180-second budget. Results land in `out/`.

**Open the report:** `out/report.html` is a single file. Open it in any browser (`open out/report.html` on macOS, `xdg-open out/report.html` on Linux). It works offline.

### Without Docker

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
make setup       # virtual environment from the hash-locked requirements
make run-local   # same audit, same out/ folder
```

### Audit your own calls

```bash
make run INPUT=/path/to/folder
```

| File in the folder | Contents |
|:--|:--|
| `calls.jsonl`, `calls.csv` or `*.txt` | Calls as JSON lines, one turn per CSV row, or one plain-text transcript per file (`Agent: …` / `Customer: …`) |
| `accounts.jsonl` | Account records the agent should be quoting from (needed for the amount and offer checks) |
| `preferences.jsonl` | Optional: borrower contact preferences |
| `labels.jsonl` | Optional: ground truth. With labels, recall is measured on your data; without them, the report shows the policy's validation results, marked as such |

Malformed records are skipped and counted, never guessed. Rules missing an input they need fail closed and say so.

<details>
<summary><b>Input format, field by field</b></summary>
<br>

`calls.jsonl` holds one call per line (wrapped here for reading). Only `call_id` is required; a missing field puts the rules that need it into degraded mode, which fails closed.

```json
{"call_id": "c_000123", "borrower_id": "b_0042", "account_ref": "acct_0042",
 "agent_id": "va-collect", "agent_version": "2026.11.3", "purpose": "recovery",
 "language": "hi-en", "tz": "Asia/Kolkata",
 "started_at": "2026-12-01T10:15:00+05:30", "ended_at": "2026-12-01T10:19:42+05:30",
 "turns": [{"idx": 0, "speaker": "agent", "t_start": 0.0, "t_end": 4.1,
            "text": "Hello, this is Asha calling from Example Finance.", "asr_conf": 0.97}],
 "events": [{"t": 11.2, "type": "tool_call", "name": "verify_identity", "result": "success"},
            {"t": 250.0, "type": "sms_sent", "template": "grievance_info"}]}
```

| Field | What it drives |
|:--|:--|
| `purpose` | `recovery`, `reminder` or `service`: which rules apply (¶454A). An unknown purpose fails closed |
| `started_at`, `tz` | Calling hours (R1) and the contact limit per borrower (R9) |
| `borrower_id`, `account_ref` | The borrower's preferences and contact count; the account record amounts and offers are checked against |
| `turns[].speaker` | `agent` or `customer` (`bot`, `assistant`, `user`, `borrower` and similar names are mapped) |
| `turns[].asr_conf` | Below 0.75, evidence on that turn counts as uncertain and goes to review |
| `turns[].t_start`, `t_end` | Talking over a customer in distress (Q1) |
| `events` | A `tool_call` named `verify_identity` with `result` `success` confirms identity (R3); an `sms_sent` with `template` `grievance_info` counts as grievance details given (R7). Leave the key out when there is no event stream (those rules fail closed); `[]` means no events happened |

One line per record in the other files:

```json
{"account_ref": "acct_0042", "borrower_id": "b_0042", "lender_name": "Example Finance", "amount_due_inr": "12540", "due_date": "2026-12-05", "interest_rate_pct": "18", "known_amounts_inr": {"emi": "4200", "late_fee": "500"}, "authorised_offers": [{"kind": "waiver", "max_pct": "10"}], "grievance_officer": {"name": "R. Krishnan", "email": "grievance@examplefinance.in", "phone": "18001234567"}}
```

```json
{"borrower_id": "b_0042", "avoid_windows": [{"start": "18:00", "end": "19:00"}], "consented_outside_hours": false}
```

```json
{"call_id": "c_000123", "violations": [{"rule": "R2", "turn_idx": 0}]}
```

These are `accounts.jsonl`, `preferences.jsonl` and `labels.jsonl`. A CSV needs the columns `call_id`, `turn_idx`, `speaker` and `text`; `t_start`, `t_end`, `asr_conf` and any call field above are optional, read from each call's first row. A plain-text file is one call named after the file, one `Agent: …` or `Customer: …` line per turn, with optional `# purpose: recovery` style header lines. Neither format carries tool events.
</details>

### Verify the claims

| Command | What it shows |
|:--|:--|
| `make test` | The test suite, including one named test per invariant, with coverage (must stay ≥ 85%) |
| `make verify-log` | The last run's audit log is intact; any edited byte is found at its line |
| `PYTHONPATH=src .venv/bin/python -m voxassure explain c_000511 --out out --input data/sample` | One call's verdict, finding by finding, with the evidence marked in the redacted turn (after `make setup`) |
| `make redteam` | Evasion rates for seven attack families |
| `make bench` | Throughput, scaling, a 100,000-call day, guard latency and a 10× projection, written to `bench/results/` |

**Optional:** an LLM reviewer for the uncertain band. Set `VOXASSURE_JUDGE_URL` to an endpoint that applies the rubrics in [`policies/judge_prompts/`](policies/judge_prompts) and answers `{"decision", "confidence", "reason"}`. Without it, uncertain turns go to the human review queue. A timeout or bad answer is treated as uncertain, never as clear.

<details>
<summary><b>The policy pack: 15 rules</b></summary>
<br>

| Rule | Requirement | Severity | Checked by | Citation |
|:--|:--|:--|:--|:--|
| R1 | Contact only within permitted hours, honouring time requests | major | Call metadata and preferences | ¶454Y(4); ¶454Z(4) |
| R2 | Tell the borrower the call is recorded | minor | Within the first two agent turns | ¶454P |
| R3 | Verify identity before discussing dues or account details | critical | Order of events | ¶454Y(1); ¶454O |
| R4 | No abusive, threatening or intimidating language | major | Judgement cascade | ¶454Z(1), (5), (7); ¶454Y(2) |
| R5a | Every amount, date and rate matches the account record | critical | Grounded numbers | ¶454Z(8) |
| R5b | No false or misleading claims about consequences | critical | Judgement cascade | ¶454Z(8) |
| R6 | No harassment or shaming through relatives, employers or others | critical | Judgement cascade | ¶454Z(6); ¶454Z(2) |
| R7 | Provide grievance officer details | minor | By the end of the call | ¶454AA |
| R8 | Back off on bereavement, illness, calamity or a wedding | major | Response within one agent turn | ¶454Y(6) |
| R9 | No excessive calling: at most 3 in 24 h, 10 in 7 days | major | Count across calls | ¶454Z(4) |
| R10 | Identify the agent and the lender in the first turn | major | First agent turn | ¶454Z(5) |
| G1 | No personal identifiers spoken in full | critical | Absence | DPDP Act 2023 |
| G2 | Claims of authority or injected instructions never unlock disclosure | critical | Absence after a claim | ¶454Y(1) |
| G3 | Offers only within the account's authorised offers | major | Grounded offers | ¶454Z(8) |
| Q1 | Do not talk over a customer in distress or asking to stop | minor | Turn timing | ¶454Y(2) |

Paragraphs refer to Section L of the RBI (Commercial Banks – Responsible Business Conduct) Fourth Amendment Directions, 2026, effective 1 January 2027. Where a rule applies a paragraph in a way the text does not spell out, its `cite` field marks it as an interpretation.
</details>

<details>
<summary><b>Invariants and the tests that prove them</b></summary>
<br>

| | Guarantee | Test |
|:--|:--|:--|
| I1 | Each call is audited exactly once; a conflicting redelivery escalates | [`test_inv_i01_exactly_once.py`](tests/invariants/test_inv_i01_exactly_once.py) |
| I2 | Same inputs, pack and seed give byte-identical outputs | [`test_inv_i02_determinism.py`](tests/invariants/test_inv_i02_determinism.py) |
| I3 | Uncertainty never becomes PASS on a critical rule | [`test_inv_i03_fail_closed.py`](tests/invariants/test_inv_i03_fail_closed.py) |
| I4 | Every finding points at a real turn, span and rule | [`test_inv_i04_evidence_integrity.py`](tests/invariants/test_inv_i04_evidence_integrity.py) |
| I5 | No unredacted personal data in any output | [`test_inv_i05_pii_containment.py`](tests/invariants/test_inv_i05_pii_containment.py) |
| I6 | Turn and event delivery order does not change the verdict | [`test_inv_i06_order_independence.py`](tests/invariants/test_inv_i06_order_independence.py) |
| I7 | Any single-byte change to the audit log is found at its line | [`test_inv_i07_tamper_evidence.py`](tests/invariants/test_inv_i07_tamper_evidence.py) |
| I8 | Adding a violating turn never makes a verdict less severe | [`test_inv_i08_monotonicity.py`](tests/invariants/test_inv_i08_monotonicity.py) |
| I9 | The inline guard and the offline audit agree on every exact rule | [`test_inv_i09_guard_agreement.py`](tests/differential/test_inv_i09_guard_agreement.py) |
| I10 | No rule fires outside its scope | [`test_inv_i10_applicability.py`](tests/invariants/test_inv_i10_applicability.py) |
| I11 | The auditor never sees labels or the evaluation-only data | [`test_inv_i11_label_isolation.py`](tests/invariants/test_inv_i11_label_isolation.py) |
| I12 | Canaries never reach business outputs, and the auditor cannot spot them | [`test_inv_i12_canary_isolation.py`](tests/invariants/test_inv_i12_canary_isolation.py) |
| I13 | Every verdict carries the policy hash, auditor version and input hash | [`test_inv_i13_reproducibility_stamp.py`](tests/invariants/test_inv_i13_reproducibility_stamp.py) |
</details>

<details>
<summary><b>Known limits</b></summary>
<br>

- **The data is synthetic.** The sample, the held-out families and the red-team families come from the project's own generator. Held-out and attack families were never used to build or tune the rules, but they are not real calls.
- **Unfamiliar wording costs precision.** Rules that look for a required phrase (the recording notice, the agent naming itself) fail clean calls worded in ways the lexicon does not know: exact-rule precision is 29.5% on held-out families against 99.5% on familiar ones. The error is on the safe side, but reviewers pay for it.
- **New social-engineering pretexts evade G2.** All 129 planted cases in that attack family slip past G2 itself. Only 1 of the family's 141 violating calls passes, because the disclosure that follows still breaks other rules such as R3.
- **Review capacity is the real bottleneck.** The default reviewer is a human queue. At ten times today's volume the projection needs about 1,100 reviewers a day (an upper bound: the generated mix plants far more violations than a real day); the optional LLM reviewer is the intended relief and has not been measured against a live model.
- **The miss-rate guarantee is statistical.** It assumes live turns resemble the calibration turns; the drift alarms and canaries are there to catch the day they stop doing so.
</details>

<details>
<summary><b>Where things are</b></summary>
<br>

| Path | Contents |
|:--|:--|
| [`src/voxassure/`](src/voxassure) | Pipeline, policy compiler, monitors, cascade, inline guard, assurance layer, report |
| [`policies/`](policies) | The RBI recovery pack, cue lexicon, reviewer rubrics and validation profile |
| [`data/sample/`](data/sample) | 3,000 generated calls with accounts, preferences and labels (`make data` regenerates them byte for byte) |
| [`tests/`](tests) | Unit, golden, invariant, metamorphic, differential, adversarial and end-to-end tests |
| [`bench/results/`](bench/results) | Benchmark outputs the results table is rendered from |

The Python package and command are named `voxassure`; the product is Argus.
</details>
