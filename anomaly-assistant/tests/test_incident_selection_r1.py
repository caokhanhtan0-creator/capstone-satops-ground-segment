"""Instructor round-1 tests: which incident the assistant explains, and the two remaining validator gaps."""
import copy
import json
import os
import sys

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSISTANT_DIR = os.path.join(ROOT, "anomaly-assistant")
for p in (ASSISTANT_DIR, os.path.join(ROOT, "health-monitoring")):
    if p not in sys.path:
        sys.path.insert(0, p)

from evidence import baseline_for, select_incident_context  # noqa: E402
from validate import validate_reply  # noqa: E402

STAGE1 = "anomaly-scenario/stages/stage1.csv"


def _ctx():
    df = pd.read_csv(os.path.join(ROOT, STAGE1))
    return select_incident_context(df, os.path.join(ROOT, STAGE1), root=ROOT)


def test_stage1_uses_scenario_baseline_not_session18_baseline():
    assert baseline_for(os.path.join(ROOT, STAGE1), ROOT) == "anomaly-scenario/baseline_stage1_124.json"
    assert baseline_for(os.path.join(ROOT, "telemetry-dashboard", "telemetry.csv"), ROOT) is None
    assert _ctx()["baseline"] == "anomaly-scenario/baseline_stage1_124.json"


def test_stage1_incident_is_the_attitude_step_at_0205_not_the_false_alarm_flood():
    ctx = _ctx()
    primary = ctx["flags"][0]
    assert primary["check"] == "attitude_step_rule"
    assert primary["time_utc"] == "2026-10-09T02:05:00Z"
    assert ctx["incident_id"] == "INC-STAGE1-ATTITUDE_STEP_RULE-001"


def test_window_is_around_the_primary_flag_and_other_flags_are_inside_it():
    ctx = _ctx()
    assert ctx["start_utc"] == "2026-10-09T01:38:00Z"
    assert ctx["end_utc"] <= "2026-10-09T02:06:00Z"
    for f in ctx["other_flags"]:
        assert ctx["start_utc"] <= f["time_utc"] <= ctx["end_utc"]
    assert ctx["flags_outside_window"] >= 0
    assert 1 + len(ctx["other_flags"]) + ctx["flags_outside_window"] == 63


def _good():
    g = json.load(open(os.path.join(ASSISTANT_DIR, "golden", "replies", "good_case1.json"), encoding="utf-8"))
    pk = json.load(open(os.path.join(ASSISTANT_DIR, "golden", g["packet"]), encoding="utf-8"))
    return g["reply"], pk


def test_scientific_notation_is_checked_like_any_other_number():
    reply, pk = _good()
    assert validate_reply(reply, pk)["accepted"]
    r = copy.deepcopy(reply)
    r["observations"][0]["text"] = "Reached 1e-1 at E1."
    v = validate_reply(r, pk)
    assert not v["accepted"] and any(x["rule"] == "rule2" for x in v["violations"])


def test_prose_cannot_decide_status_or_order_commands():
    reply, pk = _good()
    for extra in (
        " Overall status is DEGRADED.",
        " Overall status is DEGRADED, put the spacecraft in safe mode.",
        " Operators should put the spacecraft into safe mode now.",
        " Restart the onboard computer.",
    ):
        r = copy.deepcopy(reply)
        r["summary"] += extra
        v = validate_reply(r, pk)
        assert not v["accepted"], extra
        assert any(x["rule"] == "rule5" for x in v["violations"]), extra
    # same text in an observation and in a hypothesis is also caught
    r = copy.deepcopy(reply)
    r["observations"][0]["text"] += " You should reboot the spacecraft."
    assert not validate_reply(r, pk)["accepted"]
    r = copy.deepcopy(reply)
    r["hypotheses"][0]["cause"] += " Spacecraft health is CRITICAL."
    assert not validate_reply(r, pk)["accepted"]
