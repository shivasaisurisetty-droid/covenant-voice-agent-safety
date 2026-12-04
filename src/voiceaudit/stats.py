"""Small, exact statistical toolkit: intervals, zero-event bounds, drift detection."""
from __future__ import annotations

import math
from dataclasses import dataclass


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion (well behaved at k=0 and k=n)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (0.0 if k == 0 else max(0.0, centre - half), 1.0 if k == n else min(1.0, centre + half))


def zero_event_upper_bound(n: int, confidence: float = 0.95) -> float:
    """Exact one-sided upper bound on the rate after observing 0 events in n calls
    (=1-(1-conf)^(1/n); ~3/n, the 'rule of three')."""
    return 1.0 - (1.0 - confidence) ** (1.0 / n) if n > 0 else 1.0


def audit_sample_size(max_miss_rate: float, confidence: float = 0.95) -> int:
    """Calls a human must review, finding 0 misses, to claim miss-rate <= max_miss_rate."""
    return math.ceil(math.log(1 - confidence) / math.log(1 - max_miss_rate))


@dataclass
class Confusion:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 1.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


def percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


class PoissonCusum:
    """One-sided CUSUM (Page 1954) for an upward shift lambda0 -> lambda1 in a count stream.

    S_t = max(0, S_{t-1} + x_t*ln(l1/l0) - (l1-l0)); alarm when S_t > h.
    By Lorden's bound the in-control average run length is >= e^h batches.
    """

    def __init__(self, lam0: float, shift: float = 3.0, h: float = 8.0):
        self.lam0 = max(lam0, 1e-3)
        self.lam1 = self.lam0 * shift
        self.h, self.s = h, 0.0
        self._a = math.log(self.lam1 / self.lam0)
        self._b = self.lam1 - self.lam0

    def update(self, x: int) -> bool:
        self.s = max(0.0, self.s + x * self._a - self._b)
        return self.s > self.h
