"""Render results as JSON, Markdown and a dependency-free HTML dashboard (inline SVG)."""
from __future__ import annotations

import json
import os
from pathlib import Path


def write_json(path: str, obj: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def _pct(x: float, d: int = 3) -> str:
    return f"{100 * x:.{d}f}%"


def markdown(r: dict) -> str:
    b, rows = r["benchmark"], r["rules"]
    L = ["# Voice-Agent Audit Report", "",
         f"**Calls audited:** {r['calls']:,}  |  **Events:** {r['events']:,}  |  **Violations:** {r['violations']:,}  |  "
         f"**Flagged calls:** {r['flagged_calls']:,} ({_pct(r['flagged_calls'] / r['calls'], 2)})", "",
         f"**Throughput:** {b['calls_per_s']:,.0f} calls/s ({b['events_per_s']:,.0f} events/s) on {b['workers']} worker(s) "
         f"| per-call audit latency p50 {b['p50_us']:.0f}us, p99 {b['p99_us']:.0f}us, p99.9 {b['p999_us']:.0f}us", "",
         "## Per-rule results (ground truth = simulator labels)", "",
         "| Rule | Sev | Flagged | Rate [95% Wilson] | TP | FP | FN | Precision | Recall |", "|---|---|---|---|---|---|---|---|---|"]
    for x in rows:
        L.append(f"| {x['rule']} | {x['severity']} | {x['calls_flagged']} | {_pct(x['rate'])} [{_pct(x['rate_ci95'][0])}, {_pct(x['rate_ci95'][1])}] "
                 f"| {x['tp']} | {x['fp']} | {x['fn']} | {x['precision']:.4f} | {x['recall']:.4f} |")
    h, a, d = r["holdout"], r["adversarial"], r["drift"]
    L += ["", "## Out-of-distribution checks", "",
          f"- Hand-written holdout: **{h['passed']}/{h['total']}** cases exact-match (violations + clean near-misses).",
          f"- Metamorphic evasion (all violations obfuscated: spoken/full-width/Arabic-Indic digits, zero-width, homoglyph, shouting): "
          f"recall **{a['obfuscated']['recall']:.4f}**, precision **{a['obfuscated']['precision']:.4f}** "
          f"(plain: recall {a['plain']['recall']:.4f}, precision {a['plain']['precision']:.4f}).",
          f"- Drift: rule {d['regressed_rule']} regression at batch {d['change_at_batch']} -> CUSUM alarm delay "
          f"**{d['detection_delay_batches']} batch(es)** of {d['calls_per_batch']} calls; false alarms on other rules: {d['false_alarm_rules'] or 'none'}.",
          f"- Zero-event bound: {r['calls']:,} calls with 0 *missed* critical violations in sample => P(miss) <= {r['zero_bound']:.2e} @95%.",
          f"- Determinism: SHA-256 of findings identical for 1 / 2 / 4 workers and chunk sizes: **{r['determinism']['identical']}** (`{r['determinism']['digest'][:16]}...`).",
          "", "## Scaling", "", "| Workers | Calls/s |", "|---|---|"]
    L += [f"| {w} | {v:,.0f} |" for w, v in r["scaling"].items()]
    L += ["", "## Environment", "", f"Python {r['env']['python']}, {r['env']['cpus']} logical CPU(s), seed {r['env']['seed']}, "
          f"synthetic traffic profile = `covenant.simulator.DEFAULT_PROFILE`."]
    return "\n".join(L) + "\n"


def dashboard(r: dict) -> str:
    """Self-contained interactive dashboard: one HTML file, no network, no CDN, no build step."""
    tpl = (Path(__file__).with_name("dashboard_template.html")).read_text(encoding="utf-8")
    data = json.dumps(r, separators=(",", ":")).replace("</", "<\\/")
    return tpl.replace("__DATA__", data)


def write_all(outdir: str, r: dict) -> None:
    os.makedirs(outdir, exist_ok=True)
    write_json(os.path.join(outdir, "report.json"), r)
    with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as f:
        f.write(markdown(r))
    with open(os.path.join(outdir, "dashboard.html"), "w", encoding="utf-8") as f:
        f.write(dashboard(r))
