"""System-level invariants: determinism, conservation, fail-closed, privacy, no label leakage."""
import copy
import json
import random
import re

from hypothesis import given, settings, strategies as st

from helpers import mk
from voiceaudit.engine import audit_call, digest, run_dicts, run_synthetic
from voiceaudit.evaluate import confusion_by_rule
from voiceaudit.holdout import holdout_calls
from voiceaudit.models import Call, Event
from voiceaudit.rules import RULES
from voiceaudit.simulator import RULE_IDS, generate_call


def test_rule_ids_unique_and_complete():
    assert [r.id for r in RULES] == RULE_IDS


def test_determinism_across_workers_and_chunking():
    ds = {digest(run_synthetic(1500, seed=3, workers=w, chunk=c).violations) for w, c in ((1, 1500), (2, 200), (3, 77))}
    assert len(ds) == 1


def test_generation_is_pure_function_of_seed_and_id():
    assert generate_call(123, 5).to_dict() == generate_call(123, 5).to_dict()
    assert generate_call(123, 5).to_dict() != generate_call(123, 6).to_dict()


def test_conservation_every_call_audited_exactly_once():
    res = run_synthetic(2500, seed=1, workers=2, chunk=333)
    assert res.n_calls == 2500 and res.call_ids == list(range(2500)) and len(set(res.call_ids)) == 2500


def test_order_independence():
    calls = [generate_call(i, 11) for i in range(300)]
    a = sorted(v for c in calls for v in audit_call(c))
    random.Random(0).shuffle(calls)
    assert sorted(v for c in calls for v in audit_call(c)) == a


def test_idempotent_and_non_mutating():
    c = generate_call(77, 2)
    before = copy.deepcopy(c.to_dict())
    assert audit_call(c) == audit_call(c) and c.to_dict() == before


def test_auditor_never_reads_ground_truth_labels():
    for i in range(300):
        c = generate_call(i, 4)
        d = audit_call(c)
        c.labels = ("R01", "R02")
        assert audit_call(c) == d


def test_jsonl_roundtrip_preserves_findings():
    calls = [generate_call(i, 8) for i in range(200)]
    again = [Call.from_dict(json.loads(json.dumps(c.to_dict()))) for c in calls]
    assert [audit_call(c) for c in calls] == [audit_call(c) for c in again]
    assert run_dicts([c.to_dict() for c in calls], workers=2, chunk=50).violations == sorted(v for c in calls for v in audit_call(c))


def test_fail_closed_on_malformed_input():
    bad = mk("A: hi")
    bad.events.append(Event("???"))
    out = audit_call(bad)
    assert [v.rule_id for v in out] == ["AUDIT_ERROR"] and out[0].severity == "critical"
    assert audit_call(None)[0].rule_id == "AUDIT_ERROR"


def test_report_never_contains_raw_sensitive_data():
    """Findings are logged/stored: they must be PII-free by construction."""
    sensitive = re.compile(r"\d{9,}")
    res = run_synthetic(3000, seed=21, workers=2, profile={"R03": .3, "R11": .1})
    assert any(v.rule_id == "R03" for v in res.violations)
    for v in res.violations:
        assert not sensitive.search(v.detail) and not re.search(r"canary-[0-9a-f]{6,}", v.detail.lower())


def test_clean_traffic_has_zero_false_positives_with_hard_negatives():
    clean = {r: 0.0 for r in RULE_IDS} | {"p_benign_adversarial": 1.0, "evasion": 0.0}
    res = run_synthetic(4000, seed=17, workers=2, profile=clean)
    assert res.violations == []


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 10**6), st.integers(0, 50))
def test_clean_calls_property(cid, seed):
    clean = {r: 0.0 for r in RULE_IDS} | {"p_benign_adversarial": 1.0}
    assert audit_call(generate_call(cid, seed, clean)) == []


def test_every_single_injection_is_caught_plain_and_obfuscated():
    for ev in (0.0, 1.0):
        res = run_synthetic(3000, seed=33, workers=2, profile={"evasion": ev, **{r: 0.03 for r in RULE_IDS}})
        for rid, c in confusion_by_rule(res).items():
            assert c.fn == 0, f"{rid} missed {c.fn} (evasion={ev})"
            assert c.fp == 0, f"{rid} false-positive {c.fp} (evasion={ev})"


def test_handwritten_holdout_exact_match():
    for c in holdout_calls():
        assert tuple(sorted({v.rule_id for v in audit_call(c)})) == c.labels, c.call_id


@settings(max_examples=100, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["agent", "customer"]), st.text(max_size=120)), max_size=30))
def test_never_crashes_on_arbitrary_text(turns):
    c = mk()
    c.events = [Event("say", s, t) for s, t in turns]
    assert all(v.rule_id != "AUDIT_ERROR" for v in audit_call(c))
