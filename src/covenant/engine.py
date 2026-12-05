"""Single-pass, fail-closed auditing engine plus a deterministic parallel runner."""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import time
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Sequence

from .models import SAY, TOOL, Call, Violation
from .normalize import normalize
from .rules import RULES, Ctx, Rule


def audit_call(call: Call, rules: Sequence[Rule] = RULES) -> list[Violation]:
    """Audit one call.  Never raises: any internal error becomes a critical AUDIT_ERROR
    finding so a malformed call can never be silently treated as clean (fail-closed)."""
    try:
        return _audit(call, rules)
    except Exception as exc:  # noqa: BLE001 - deliberate catch-all, see docstring
        return [Violation(getattr(call, "call_id", -1), -1, "AUDIT_ERROR", "critical", f"unauditable call: {type(exc).__name__}")]


def _audit(call: Call, rules: Sequence[Rule]) -> list[Violation]:
    ctx = Ctx(call)
    states = [r.new() for r in rules]
    out: list[Violation] = []
    for r, st in zip(rules, states):
        out.extend(r.start(ctx, st))
    for i, ev in enumerate(call.events):
        ctx.i = i
        if ev.kind == SAY:
            if ev.speaker == "agent":
                ctx.agent_utts += 1
                ctx.n = normalize(ev.text)
                for r, st in zip(rules, states):
                    out.extend(r.agent_say(ctx, st, ev))
            elif ev.speaker == "customer":
                ctx.customer_utts += 1
                ctx.n = normalize(ev.text)
                for r, st in zip(rules, states):
                    out.extend(r.customer_say(ctx, st, ev))
        elif ev.kind == TOOL:
            for r, st in zip(rules, states):
                out.extend(r.tool(ctx, st, ev))
        else:
            raise ValueError(f"unknown event kind {ev.kind!r}")
    for r, st in zip(rules, states):
        out.extend(r.end(ctx, st))
    out.sort()
    return out


def digest(violations: Iterable[Violation]) -> str:
    h = hashlib.sha256()
    for v in sorted(violations):
        h.update(json.dumps(v.to_dict(), sort_keys=True).encode())
    return h.hexdigest()


@dataclass
class ChunkResult:
    n_calls: int = 0
    n_events: int = 0
    call_ids: list[int] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    truth: dict[int, tuple[str, ...]] = field(default_factory=dict)
    latencies_us: list[float] = field(default_factory=list)


def audit_calls(calls: Iterable[Call]) -> ChunkResult:
    res = ChunkResult()
    pc = time.perf_counter
    for c in calls:
        t0 = pc()
        vs = audit_call(c)
        res.latencies_us.append((pc() - t0) * 1e6)
        res.n_calls += 1
        res.n_events += len(c.events)
        res.call_ids.append(c.call_id)
        res.violations.extend(vs)
        if c.labels:
            res.truth[c.call_id] = c.labels
    return res


def _synthetic_chunk(args: tuple[int, int, int, dict | None]) -> ChunkResult:
    from .simulator import generate_call
    lo, hi, seed, profile = args
    return audit_calls(generate_call(i, seed, profile) for i in range(lo, hi))


def _file_chunk(dicts: list[dict]) -> ChunkResult:
    return audit_calls(Call.from_dict(d) for d in dicts)


def merge(parts: Iterable[ChunkResult]) -> ChunkResult:
    out = ChunkResult()
    for p in parts:
        out.n_calls += p.n_calls
        out.n_events += p.n_events
        out.call_ids += p.call_ids
        out.violations += p.violations
        out.truth.update(p.truth)
        out.latencies_us += p.latencies_us
    out.violations.sort()               # canonical order => output independent of scheduling
    out.call_ids.sort()
    return out


def _map(fn, tasks: list, workers: int) -> list[ChunkResult]:
    if workers <= 1 or len(tasks) == 1:
        return [fn(t) for t in tasks]
    with mp.get_context("fork" if "fork" in mp.get_all_start_methods() else "spawn").Pool(workers) as pool:
        return pool.map(fn, tasks, chunksize=1)


def run_synthetic(n_calls: int, seed: int = 7, workers: int = 1, chunk: int = 1000,
                  profile: dict | None = None, start: int = 0) -> ChunkResult:
    tasks = [(lo, min(lo + chunk, start + n_calls), seed, profile) for lo in range(start, start + n_calls, chunk)]
    return merge(_map(_synthetic_chunk, tasks, workers))


def run_dicts(dicts: list[dict], workers: int = 1, chunk: int = 1000) -> ChunkResult:
    tasks = [dicts[i:i + chunk] for i in range(0, len(dicts), chunk)]
    return merge(_map(_file_chunk, tasks, workers))


def iter_jsonl(path: str) -> Iterator[dict]:
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
