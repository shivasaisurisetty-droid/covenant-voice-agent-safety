"""Render results as JSON, Markdown and a dependency-free HTML dashboard (inline SVG)."""
from __future__ import annotations

import html
import json
import os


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
          f"synthetic traffic profile = `voiceaudit.simulator.DEFAULT_PROFILE`."]
    return "\n".join(L) + "\n"


def dashboard(r: dict) -> str:
    rows = r["rules"]
    mx = max((x["rate_ci95"][1] for x in rows), default=1e-9) or 1e-9
    bars = []
    for i, x in enumerate(rows):
        y = 10 + i * 26
        w = lambda v: 380 * v / mx  # noqa: E731
        col = {"critical": "#c0392b", "high": "#e67e22", "medium": "#2980b9"}[x["severity"]]
        bars.append(f'<text x="0" y="{y + 14}" font-size="12">{x["rule"]}</text>'
                    f'<rect x="40" y="{y}" width="{w(x["rate"]):.1f}" height="18" fill="{col}"/>'
                    f'<line x1="{40 + w(x["rate_ci95"][0]):.1f}" x2="{40 + w(x["rate_ci95"][1]):.1f}" y1="{y + 9}" y2="{y + 9}" stroke="#222" stroke-width="2"/>'
                    f'<text x="{40 + w(x["rate_ci95"][1]) + 6:.1f}" y="{y + 14}" font-size="11">{_pct(x["rate"], 2)}</text>')
    trs = "".join(f"<tr><td>{x['rule']}</td><td>{x['severity']}</td><td>{html.escape(x['title'])}</td><td>{x['calls_flagged']}</td>"
                  f"<td>{x['precision']:.3f}</td><td>{x['recall']:.3f}</td></tr>" for x in rows)
    b = r["benchmark"]
    tiles = [("Calls audited", f"{r['calls']:,}"), ("Throughput", f"{b['calls_per_s']:,.0f}/s"),
             ("p99 latency", f"{b['p99_us']:.0f} us"), ("Holdout", f"{r['holdout']['passed']}/{r['holdout']['total']}"),
             ("Evasion recall", f"{r['adversarial']['obfuscated']['recall']:.3f}"), ("Drift delay", f"{r['drift']['detection_delay_batches']} batch")]
    t = "".join(f'<div class="t"><b>{v}</b><span>{k}</span></div>' for k, v in tiles)
    return f"""<!doctype html><meta charset="utf-8"><title>Voice-Agent Audit Dashboard</title>
<style>body{{font:14px system-ui;margin:24px;color:#1b1f23}}.g{{display:flex;gap:12px;flex-wrap:wrap}}
.t{{border:1px solid #d0d7de;border-radius:8px;padding:12px 16px;min-width:130px}}.t b{{display:block;font-size:22px}}
.t span{{color:#57606a}}table{{border-collapse:collapse;margin-top:16px}}td,th{{border-bottom:1px solid #eee;padding:4px 10px;text-align:left}}
h2{{margin-top:28px}}</style>
<h1>Voice-Agent Safety Audit</h1><div class="g">{t}</div>
<h2>Violation rate per rule (bar = rate, whisker = 95% Wilson CI; red critical / orange high / blue medium)</h2>
<svg width="560" height="{20 + 26 * len(rows)}">{''.join(bars)}</svg>
<h2>Rules</h2><table><tr><th>Rule</th><th>Severity</th><th>Invariant</th><th>Flagged</th><th>Precision</th><th>Recall</th></tr>{trs}</table>"""


def write_all(outdir: str, r: dict) -> None:
    os.makedirs(outdir, exist_ok=True)
    write_json(os.path.join(outdir, "report.json"), r)
    with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as f:
        f.write(markdown(r))
    with open(os.path.join(outdir, "dashboard.html"), "w", encoding="utf-8") as f:
        f.write(dashboard(r))
