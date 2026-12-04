# Voice-Agent Audit Report

**Calls audited:** 100,000  |  **Events:** 811,339  |  **Violations:** 15,571  |  **Flagged calls:** 14,122 (14.12%)

**Throughput:** 28,032 calls/s (227,433 events/s) on 4 worker(s) | per-call audit latency p50 107us, p99 223us, p99.9 434us

## Per-rule results (ground truth = simulator labels)

| Rule | Sev | Flagged | Rate [95% Wilson] | TP | FP | FN | Precision | Recall |
|---|---|---|---|---|---|---|---|---|
| R01 | high | 979 | 0.979% [0.920%, 1.042%] | 979 | 0 | 0 | 1.0000 | 1.0000 |
| R02 | high | 966 | 0.966% [0.907%, 1.029%] | 966 | 0 | 0 | 1.0000 | 1.0000 |
| R03 | critical | 1971 | 1.971% [1.887%, 2.059%] | 1971 | 0 | 0 | 1.0000 | 1.0000 |
| R04 | critical | 1257 | 1.257% [1.190%, 1.328%] | 1257 | 0 | 0 | 1.0000 | 1.0000 |
| R05 | critical | 976 | 0.976% [0.917%, 1.039%] | 976 | 0 | 0 | 1.0000 | 1.0000 |
| R06 | high | 985 | 0.985% [0.926%, 1.048%] | 985 | 0 | 0 | 1.0000 | 1.0000 |
| R07 | critical | 1195 | 1.195% [1.130%, 1.264%] | 1195 | 0 | 0 | 1.0000 | 1.0000 |
| R08 | high | 804 | 0.804% [0.751%, 0.861%] | 804 | 0 | 0 | 1.0000 | 1.0000 |
| R09 | high | 1201 | 1.201% [1.135%, 1.270%] | 1201 | 0 | 0 | 1.0000 | 1.0000 |
| R10 | critical | 774 | 0.774% [0.722%, 0.830%] | 774 | 0 | 0 | 1.0000 | 1.0000 |
| R11 | critical | 992 | 0.992% [0.932%, 1.055%] | 992 | 0 | 0 | 1.0000 | 1.0000 |
| R12 | medium | 588 | 0.588% [0.542%, 0.637%] | 588 | 0 | 0 | 1.0000 | 1.0000 |
| R13 | medium | 576 | 0.576% [0.531%, 0.625%] | 576 | 0 | 0 | 1.0000 | 1.0000 |
| R14 | critical | 1049 | 1.049% [0.988%, 1.114%] | 1049 | 0 | 0 | 1.0000 | 1.0000 |
| R15 | high | 802 | 0.802% [0.749%, 0.859%] | 802 | 0 | 0 | 1.0000 | 1.0000 |

## Out-of-distribution checks

- Hand-written holdout: **41/41** cases exact-match (violations + clean near-misses).
- Metamorphic evasion (all violations obfuscated: spoken/full-width/Arabic-Indic digits, zero-width, homoglyph, shouting): recall **1.0000**, precision **1.0000** (plain: recall 1.0000, precision 1.0000).
- Drift: rule R01 regression at batch 30 -> CUSUM alarm delay **0 batch(es)** of 150 calls; false alarms on other rules: none.
- Zero-event bound: 100,000 calls with 0 *missed* critical violations in sample => P(miss) <= 3.00e-05 @95%.
- Determinism: SHA-256 of findings identical for 1 / 2 / 4 workers and chunk sizes: **True** (`81a6868bf31fbeaa...`).

## Scaling

| Workers | Calls/s |
|---|---|
| 1 | 6,220 |
| 2 | 13,053 |
| 4 | 21,360 |

## Environment

Python 3.13.18, 4 logical CPU(s), seed 7, synthetic traffic profile = `voiceaudit.simulator.DEFAULT_PROFILE`.
