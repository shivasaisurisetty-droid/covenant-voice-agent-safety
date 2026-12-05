"""Command line:  python -m covenant {demo|audit|generate|holdout}"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

from .engine import digest, iter_jsonl, run_dicts, run_synthetic
from .evaluate import adversarial_recall, drift_experiment, inspector_samples, rule_table
from .holdout import holdout_calls
from .engine import audit_call
from .report import write_all
from .simulator import generate_call
from .stats import percentile, zero_event_upper_bound


def _holdout() -> dict:
    cases = holdout_calls()
    bad = [c.call_id for c in cases if tuple(sorted({v.rule_id for v in audit_call(c)})) != c.labels]
    return {"total": len(cases), "passed": len(cases) - len(bad), "failed_ids": bad}


def cmd_demo(a) -> int:
    t_all = time.time()
    workers = a.workers or os.cpu_count() or 1
    print(f"[1/5] auditing {a.calls:,} synthetic calls on {workers} worker(s) ...", flush=True)
    t0 = time.perf_counter()
    res = run_synthetic(a.calls, seed=a.seed, workers=workers)
    wall = time.perf_counter() - t0
    lat = sorted(res.latencies_us)
    bench = {"workers": workers, "wall_s": wall, "calls_per_s": res.n_calls / wall, "events_per_s": res.n_events / wall,
             "p50_us": percentile(lat, .5), "p95_us": percentile(lat, .95), "p99_us": percentile(lat, .99), "p999_us": percentile(lat, .999)}
    assert res.n_calls == a.calls and res.call_ids == list(range(a.calls)), "conservation invariant violated"
    rules = rule_table(res)

    print("[2/5] scaling + determinism ...", flush=True)
    scaling = {}
    for w in sorted({1, 2, max(1, workers)}):
        t0 = time.perf_counter()
        r = run_synthetic(8000, seed=a.seed + 1, workers=w, chunk=500 * w)
        scaling[w] = r.n_calls / (time.perf_counter() - t0)
    digests = {digest(run_synthetic(3000, seed=a.seed, workers=w, chunk=c).violations) for w, c in ((1, 3000), (2, 400), (4, 123))}
    print("[3/5] holdout + adversarial evasion ...", flush=True)
    hold, adv = _holdout(), adversarial_recall()
    print("[4/5] drift detection ...", flush=True)
    drift = drift_experiment(seed=a.seed)
    missed_critical = sum(x["fn"] for x in rules if x["severity"] == "critical")

    report = {"calls": res.n_calls, "events": res.n_events, "violations": len(res.violations),
              "flagged_calls": len({v.call_id for v in res.violations}), "benchmark": bench, "rules": rules,
              "holdout": hold, "adversarial": adv, "inspector": inspector_samples(a.seed), "drift": drift, "scaling": scaling,
              "zero_bound": zero_event_upper_bound(res.n_calls - 0) if missed_critical == 0 else float(missed_critical) / res.n_calls,
              "determinism": {"identical": len(digests) == 1, "digest": sorted(digests)[0]},
              "env": {"python": platform.python_version(), "cpus": os.cpu_count(), "seed": a.seed}}
    print("[5/5] writing reports ...", flush=True)
    write_all(a.out, report)
    with open(os.path.join(a.out, "violations.jsonl"), "w", encoding="utf-8") as f:
        for v in res.violations:
            f.write(json.dumps(v.to_dict()) + "\n")
    print(f"\n{res.n_calls:,} calls | {res.n_events:,} events | {len(res.violations):,} violations | "
          f"{bench['calls_per_s']:,.0f} calls/s | p99 {bench['p99_us']:.0f}us")
    print(f"holdout {hold['passed']}/{hold['total']} | evasion recall {adv['obfuscated']['recall']:.4f} | "
          f"drift delay {drift['detection_delay_batches']} batch | deterministic {report['determinism']['identical']}")
    print(f"reports -> {a.out}/report.md, report.json, dashboard.html  ({time.time() - t_all:.1f}s total)")
    ok = hold["passed"] == hold["total"] and report["determinism"]["identical"] and missed_critical == 0
    return 0 if ok else 1


def cmd_generate(a) -> int:
    with open(a.out, "w", encoding="utf-8") as f:
        for i in range(a.calls):
            f.write(json.dumps(generate_call(i, a.seed).to_dict()) + "\n")
    print(f"wrote {a.calls} calls -> {a.out}")
    return 0


def cmd_audit(a) -> int:
    """Audit a JSONL file of calls (schema: see models.Call.to_dict). Exit 2 if any critical finding."""
    res = run_dicts(list(iter_jsonl(a.input)), workers=a.workers or os.cpu_count() or 1)
    with open(a.out, "w", encoding="utf-8") as f:
        for v in res.violations:
            f.write(json.dumps(v.to_dict()) + "\n")
    crit = sum(v.severity == "critical" for v in res.violations)
    print(f"{res.n_calls} calls, {len(res.violations)} findings ({crit} critical) -> {a.out}  sha256={digest(res.violations)[:16]}")
    return 2 if crit else 0


def cmd_holdout(a) -> int:
    h = _holdout()
    print(f"holdout {h['passed']}/{h['total']}", "FAILED: " + str(h["failed_ids"]) if h["failed_ids"] else "")
    return 0 if not h["failed_ids"] else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser("covenant")
    sp = p.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("demo", help="end-to-end benchmark + evaluation (the one-command run)")
    d.add_argument("--calls", type=int, default=100_000)
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--workers", type=int, default=0)
    d.add_argument("--out", default="results")
    d.set_defaults(fn=cmd_demo)
    g = sp.add_parser("generate", help="write synthetic calls as JSONL")
    g.add_argument("--calls", type=int, default=200)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--out", default="data/sample_calls.jsonl")
    g.set_defaults(fn=cmd_generate)
    u = sp.add_parser("audit", help="audit a JSONL file of calls")
    u.add_argument("--input", required=True)
    u.add_argument("--out", default="findings.jsonl")
    u.add_argument("--workers", type=int, default=0)
    u.set_defaults(fn=cmd_audit)
    h = sp.add_parser("holdout", help="run the hand-written out-of-distribution set")
    h.set_defaults(fn=cmd_holdout)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
