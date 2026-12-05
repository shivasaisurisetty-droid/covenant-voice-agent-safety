import json
import re

from covenant.evaluate import inspector_samples, rule_table
from covenant.engine import run_synthetic
from covenant.report import dashboard
from covenant.rules import RULES


def test_every_rule_has_short_name_and_example_call():
    rows = rule_table(run_synthetic(500, seed=1))
    assert all(r["name"] for r in rows) and len(rows) == len(RULES)
    covered = {r for c in inspector_samples(7) for r in c["rules"]}
    assert covered >= {r.id for r in RULES}, "dashboard must show a real example of every invariant"


def test_inspector_withholds_sensitive_utterances():
    for c in inspector_samples(7):
        for e in c["events"]:
            if {"R03", "R11"} & set(e["flags"]):
                assert "withheld" in e["text"] and not re.search(r"\d{9,}|canary-", e["text"].lower())


def test_dashboard_is_self_contained_and_embeds_valid_json():
    r = {"calls": 1, "events": 1, "violations": 0, "flagged_calls": 0, "rules": [], "inspector": [], "x": "</script>"}
    html = dashboard(r)
    assert "__DATA__" not in html and "</script><" not in html.split("const D = ")[1].split(";\n")[0]
    assert not re.search(r'(?:src|href)="https?://', html), "dashboard must work offline (no CDN)"
    blob = html.split("const D = ", 1)[1].split(";\nconst $", 1)[0]
    assert json.loads(blob.replace("<\\/", "</"))["calls"] == 1
