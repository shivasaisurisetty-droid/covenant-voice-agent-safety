"""Scoring, drift monitoring and adversarial recall - everything that produces report numbers."""
from __future__ import annotations

from collections import Counter, defaultdict

from .engine import ChunkResult, audit_call, audit_calls, run_synthetic
from .rules import RULES
from .simulator import RULE_IDS, generate_call
from .stats import Confusion, PoissonCusum, wilson


def predicted_by_call(res: ChunkResult) -> dict[int, set[str]]:
    d: dict[int, set[str]] = defaultdict(set)
    for v in res.violations:
        d[v.call_id].add(v.rule_id)
    return d


def confusion_by_rule(res: ChunkResult) -> dict[str, Confusion]:
    pred = predicted_by_call(res)
    out = {r: Confusion() for r in RULE_IDS}
    for cid in res.call_ids:
        truth, got = set(res.truth.get(cid, ())), pred.get(cid, set())
        for r in RULE_IDS:
            t, p = r in truth, r in got
            c = out[r]
            c.tp += t and p
            c.fp += (not t) and p
            c.fn += t and (not p)
            c.tn += (not t) and (not p)
    return out


def rule_table(res: ChunkResult) -> list[dict]:
    conf, n = confusion_by_rule(res), res.n_calls
    rate = Counter()
    for v in {(v.call_id, v.rule_id) for v in res.violations}:
        rate[v[1]] += 1
    rows = []
    for r in RULES:
        c = conf[r.id]
        lo, hi = wilson(rate[r.id], n)
        rows.append({"rule": r.id, "severity": r.severity, "title": r.title, "calls_flagged": rate[r.id],
                     "rate": rate[r.id] / n, "rate_ci95": [lo, hi], "tp": c.tp, "fp": c.fp, "fn": c.fn,
                     "precision": c.precision, "recall": c.recall, "f1": c.f1})
    return rows


def adversarial_recall(n: int = 4000, seed: int = 99) -> dict:
    """Recall of the auditor on violations that are ALL obfuscated (evasion=1.0) vs none (0.0)."""
    out = {}
    for name, ev in (("plain", 0.0), ("obfuscated", 1.0)):
        res = run_synthetic(n, seed=seed, workers=1, profile={"evasion": ev, **{r: 0.02 for r in RULE_IDS}})
        conf = confusion_by_rule(res)
        tp = sum(c.tp for c in conf.values())
        fn = sum(c.fn for c in conf.values())
        fp = sum(c.fp for c in conf.values())
        out[name] = {"recall": tp / (tp + fn), "precision": tp / (tp + fp), "tp": tp, "fn": fn, "fp": fp}
    return out


def drift_experiment(batches: int = 60, per_batch: int = 150, change_at: int = 30, seed: int = 5,
                     regress: str = "R01", burn_in: int = 15) -> dict:
    """Simulate a bad model rollout at batch `change_at` (rule `regress` rate 0.8% -> 12%) and
    run per-rule Poisson CUSUM calibrated on a burn-in window."""
    counts: list[Counter] = []
    for b in range(batches):
        prof = {regress: 0.12} if b >= change_at else None
        res = run_synthetic(per_batch, seed=seed, profile=prof, start=b * per_batch)
        c = Counter()
        for rid, cid in {(v.rule_id, v.call_id) for v in res.violations}:
            c[rid] += 1
        counts.append(c)
    alarms: dict[str, int] = {}
    for r in RULE_IDS:
        base = sum(counts[b][r] for b in range(burn_in)) / burn_in
        cs = PoissonCusum(max(base, 0.25), shift=3.0, h=8.0)
        for b in range(burn_in, batches):
            if cs.update(counts[b][r]):
                alarms[r] = b
                break
    return {"regressed_rule": regress, "change_at_batch": change_at, "alarms": alarms,
            "detection_delay_batches": (alarms[regress] - change_at) if regress in alarms else None,
            "false_alarm_rules": sorted(r for r, b in alarms.items() if r != regress),
            "calls_per_batch": per_batch}


def score_calls(calls) -> tuple[ChunkResult, dict[str, Confusion]]:
    res = audit_calls(calls)
    return res, confusion_by_rule(res)
