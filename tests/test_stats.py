import math

from voiceaudit.stats import PoissonCusum, audit_sample_size, wilson, zero_event_upper_bound, percentile
from voiceaudit.evaluate import drift_experiment


def test_wilson_contains_point_and_handles_edges():
    lo, hi = wilson(50, 100)
    assert lo < .5 < hi and 0.40 < lo and hi < 0.60
    assert wilson(0, 1000)[0] == 0.0 and 0 < wilson(0, 1000)[1] < 0.005
    assert wilson(0, 0) == (0.0, 1.0)


def test_rule_of_three():
    assert abs(zero_event_upper_bound(100_000) - 3e-5) < 3e-7
    assert audit_sample_size(0.01) == 299


def test_cusum_quiet_in_control_and_alarms_on_shift():
    cs = PoissonCusum(1.0, shift=3.0, h=8.0)
    assert not any(cs.update(1) for _ in range(500))
    assert any(cs.update(5) for _ in range(5))


def test_percentile():
    assert percentile([1, 2, 3, 4, 5], .5) == 3 and math.isclose(percentile([0, 10], .25), 2.5)


def test_drift_detected_without_false_alarms():
    d = drift_experiment(batches=40, per_batch=150, change_at=25, burn_in=12)
    assert d["detection_delay_batches"] is not None and d["detection_delay_batches"] <= 2
    assert d["false_alarm_rules"] == []
