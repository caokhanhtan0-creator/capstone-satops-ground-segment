"""Offline unit and artifact verification tests for starlink-case-study."""
from __future__ import annotations

import csv
import json
import os
import sys

STUDY_DIR = os.path.dirname(os.path.abspath(__file__))
if STUDY_DIR not in sys.path:
    sys.path.insert(0, STUDY_DIR)

from analysis import (  # noqa: E402
    CIRCULAR_ORBIT_ASSUMPTION,
    MIN_ELEVATION_DEG,
    classify_shell_or_outlier,
    period_and_circular_altitude,
)


def test_sanity_circular_orbit_formulas():
    assert CIRCULAR_ORBIT_ASSUMPTION is True
    assert MIN_ELEVATION_DEG == 25.0

    # Session 29 sanity check: ~15.05 rev/day -> ~95.6 min period, ~550 km altitude
    p550, a550 = period_and_circular_altitude(15.05)
    assert 95.5 <= p550 <= 95.8
    assert 545.0 <= a550 <= 555.0

    # Session 29 sanity check: ~15.7 rev/day -> ~91.5 min period, ~350 km altitude
    p350, a350 = period_and_circular_altitude(15.70)
    assert 91.5 <= p350 <= 91.8
    assert 355.0 <= a350 <= 365.0


def test_shell_and_outlier_classification():
    _, is_out_main, code_main = classify_shell_or_outlier(53.18, 465.0, 0.0002)
    assert is_out_main is False
    assert code_main == "shell_53_2deg_main"

    _, is_out_decay, code_decay = classify_shell_or_outlier(53.14, 336.0, 0.0003)
    assert is_out_decay is True
    assert code_decay == "final_deorbit_below_345km"


def test_committed_starlink_outputs_consistent():
    summary = json.load(open(os.path.join(STUDY_DIR, "analysis_summary.json"), encoding="utf-8"))
    total_sats = summary["total_satellites"]
    assert total_sats == 10590

    shell_sum = sum(x["satellite_count"] for x in summary["part_b_shells"])
    outlier_sum = summary["part_b_outlier_total"]
    assert shell_sum + outlier_sum == total_sats

    sat_rows = list(csv.DictReader(open(os.path.join(STUDY_DIR, "satellites.csv"), encoding="utf-8")))
    assert len(sat_rows) == total_sats

    hc = summary["part_c_hanoi"]
    assert 1 < hc["snapshot_count_above_25deg"] < total_sats
    assert 1 < hc["day_24h_min_count"] <= hc["day_24h_avg_count"] <= hc["day_24h_max_count"] < total_sats
    assert hc["handover_1h_10s"]["total_switches"] == 118
    assert hc["handover_1h_10s"]["median_dwell_seconds"] == 30.0
    assert hc["handover_1h_10s"]["max_dwell_seconds"] == 70
    assert hc["handover_1h_5s"]["total_switches"] == 120
    assert hc["handover_1h_5s"]["max_dwell_seconds"] == 65

    claims_doc = json.load(open(os.path.join(STUDY_DIR, "part_e_claims.json"), encoding="utf-8"))
    assert len(claims_doc["claims"]) >= 8
