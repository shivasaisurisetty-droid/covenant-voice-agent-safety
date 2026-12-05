# Problem 4 – AI Voice Agent Safety & Invariant Verification — "Covenant"

**Candidate Name:** Shiva Sai Surisetty
**Institution & Roll Identifier:** VIT Vellore | 23BCE0038
**GitHub Repository Link:** https://github.com/shivasaisurisetty-droid/covenant-voice-agent-safety
**Target Commit Hash:** 7469be0eae5e722378983c500d48575783758ff5 (code-identical to the submitted commit; only this line differs)

## 1. Problem Definition
Voice agents act autonomously on lending calls (balances, refunds, EMI debits). At 100k calls/day, manual QA covers <1%, yet one leaked card number or double debit is a regulatory incident. Need: a framework that continuously audits every call against policy, with known error rates and drift alarms, and that is itself verified.

## 2. Solution Approach with use case
1. Calls (transcript + tool trace + metadata) stream in as JSONL.
2. One pass evaluates 15 invariants (R01–R15, see README) and emits redacted findings with severity.
3. Dashboard: per-rule rate (95% Wilson CI), precision/recall, latency, drift alarms. `audit` exits 2 on any critical finding, gating a new agent build.

Use case: a model release stops saying "I am an AI"; CUSUM alarms within one 150-call batch.

Trade-offs: deterministic rules over an LLM judge (auditable, µs latency, reproducible; cost: bounded paraphrase recall, so a judge is added on sampled traffic, §7). Fail-closed over fail-open. Findings store the violation *kind*, never the value.

## 3. User Interface
`results/dashboard.html`: offline and interactive: filterable invariant board, hoverable charts, dark mode, and a **live call replay** where 15 monitors flip red as violations occur (sensitive utterances withheld). Also `report.md` and a CLI.

## 4. System Architecture & Technical Approach
* **Formulation:** a call is an event trace; each invariant is a safety property implemented as a finite-state monitor (O(events) time, O(1) state). Rates are Bernoulli → Wilson intervals; "no miss in n calls" → bound 1-(1-c)^(1/n) ≈ 3/n; drift → Poisson CUSUM (in-control ARL ≥ e^h).
* **Sensitive data:** canonicalise (NFKC, zero-width strip, homoglyph fold, any-script digits), extract digit runs incl. spoken ("double four"), then checksum (Luhn cards, Verhoeff Aadhaar, PAN category letter) so order IDs and dates are not flagged.
* **Negation** is clause-scoped ("No, I'm a real person" is not negated).
* **Parallelism:** `call = f(seed,id)`; shards share nothing; fork pool; output canonically sorted.

## 5. Invariants, Concurrency & Edge Conditions
Tested system invariants: **determinism** (findings SHA-256 identical across 1/2/3 workers and any chunking); **conservation** (each call audited exactly once); order independence; **fail-closed** (malformed call → critical `AUDIT_ERROR`); **no label leakage**; **PII-free findings**; no crash on arbitrary unicode (Hypothesis).
Edge/adversarial cases: refund at exactly the limit, `NaN`/`Infinity`/negative amounts, 08:59/09:00/21:00 boundaries, retry after failed charge (legal) vs duplicate success (illegal), failed auth then account call, masked cards, non-Luhn 16-digit IDs, "we will never ask for your OTP", honest "I'm an AI", spoken/full-width/Arabic-Indic digits, zero-width and homoglyph keywords.

## 6. Empirical Benchmarks
Env: Python 3.13, 4 vCPU container, seed 7, synthetic traffic (~14% of calls carry a violation, 35% of those obfuscated, 25% carry benign adversarial noise).
* 100,000 calls / 811,339 events / 15,571 findings; full run ≈10–13 s → **≈20–28k calls/s** (varies with machine load; committed run: 20,518). Per-call latency p50 ≈110–140 µs, p99 ≈220–320 µs. Workers 1→2→4: 6.1k → 10.8k → 14.8k calls/s.
* All 15 rules: precision = recall = 1.000 vs simulator labels (0 FP / 0 FN).
* **Hand-written holdout (41 cases, new phrasing, tricky negatives): 41/41.** Fully obfuscated violations: recall 1.000, precision 1.000.
* Drift: 0.8%→12% rule regression alarmed with 0-batch delay; no false alarms.
* Caveat: simulator and rules share my assumptions. I fixed one holdout gap (OTP window) after seeing it, so the holdout is not fully blind; real traffic will score lower.

## 7. Trade-Off Analysis & Scalability Limits
Checksums leave a ~10% chance a random 12/16-digit ID is flagged (fail-safe). Digit runs split at 2-digit tokens (date safety), so a number read in pairs evades R03: known limitation.
At 10× (≈12 calls/s) compute is still idle; bottlenecks are (a) ingestion/JSON parsing, (b) paraphrase coverage, (c) post-hoc rather than real-time detection. Remediation: Kafka partitioned by `call_id` with the same stateless workers; incremental per-event API (rules are already online state machines) for mid-call interdiction of R03/R07/R09; LLM judge on a risk-stratified 2% sample; human review sized by `audit_sample_size` (299 clean reviews ⇒ miss-rate ≤1% @95%).

## 8. AI Assistance Audit Log
**Tools:** Claude (Anthropic) via Claude Code drafted the code, tests and this write-up; I review and defend it. <!-- add any other tool you actually used -->
**Flaws in AI-generated logic, found by measurement and fixed:**
1. *Sliding-window checksum scan* multiplied the 10% Luhn/Verhoeff false-positive rate by the window count → 13 FPs/5k calls. Fix: whole-run checks only.
2. *Negation ignored clause boundaries*: "No, I'm a real person" was read as negated → missed R15. Fix: clause-scoped negation.
3. *Escalation used a permanent `done` flag*: an earlier handoff silenced a later distress trigger. Fix: per-trigger handoff.
4. *PAN regex matched random hex canary tokens* → one FP visible only at 100k scale. Fix: valid PAN category letter.
