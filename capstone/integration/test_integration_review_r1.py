"""Instructor round-1 tests for Session 33 (hand-computed expectations, see INSTRUCTOR_R1_NOTES.md).

Written before the fixes: tests 1, 2, 3, 4 and 5 fail on ss33 063cdba.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import pytest

INT_DIR = Path(__file__).resolve().parent
REPO_ROOT = INT_DIR.parents[1]
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

from downlink_budget import simulate_downlink_queue  # noqa: E402
from run_capstone import run_pipeline  # noqa: E402

# PASS-001 = Hanoi 03:47:30Z - 03:54:50Z (windows_capstone.csv, RAAN 45). The onboard trace has one row per
# 60 s from 00:00:00Z (240 rows). Rows up to 03:54:00Z are <= LOS: 3*60 + 54 + 1 = 235 rows delivered.
PASS1_AOS = "2026-11-27T03:47:30Z"
PASS1_LOS = "2026-11-27T03:54:50Z"


def test_1_dashboard_is_never_green_when_detector_flagged(tmp_path: Path) -> None:
    """E6: the burst (01:20-01:32Z) ended long before the dump, so the NEWEST row is nominal."""
    res = run_pipeline(
        run_id="r1_e6", out_base=tmp_path, telemetry_seed=104, telemetry_normal_only=False,
        telemetry_fault_family="corrupted_frame_burst", telemetry_onset_step=80,
    )
    tlm = res["stages_by_name"]["stage7_detector_dashboard"]
    assert tlm["flag_count"] > 0
    assert tlm["domain"] == "ground_chain"
    assert tlm["dashboard_latest_row_level"] == "success"      # honest: the last row is nominal
    assert tlm["dashboard_overall_level"] == "warning"         # but the banner must not be green


def test_2_freshness_is_not_vacuous(tmp_path: Path) -> None:
    """Looking at the dashboard 30 min after LOS must read STALE (limit 300 s), not FRESH."""
    now = run_pipeline(run_id="r1_now", out_base=tmp_path, viewed_after_s=0.0)
    late = run_pipeline(run_id="r1_late", out_base=tmp_path, viewed_after_s=1800.0)
    assert now["stages_by_name"]["stage7_detector_dashboard"]["dashboard_freshness"] == "FRESH"
    s7 = late["stages_by_name"]["stage7_detector_dashboard"]
    assert s7["dashboard_freshness"] == "STALE"
    assert s7["dashboard_overall_level"] != "success"


def test_3_only_rows_recorded_before_los_are_delivered(tmp_path: Path) -> None:
    res = run_pipeline(run_id="r1_rows", out_base=tmp_path, telemetry_seed=11)
    s7 = res["stages_by_name"]["stage7_detector_dashboard"]
    assert s7["delivering_pass_start_utc"] == PASS1_AOS
    assert s7["delivering_pass_end_utc"] == PASS1_LOS
    assert s7["rows_recorded"] == 240
    assert s7["rows_delivered"] == 235
    delivered = list(csv.DictReader((tmp_path / "r1_rows" / "pass_PASS-001_telemetry_delivered_simulated.csv").open()))
    assert len(delivered) == 235
    assert delivered[-1]["timestamp_utc"] == "2026-11-27T03:54:00Z"
    assert s7["flag_count"] == 0


def test_4_operator_learns_at_the_next_contact_not_at_the_detector_time(tmp_path: Path) -> None:
    """E5: first flag (data time) 01:41:00Z; the first contact is 03:47:30Z, so 7590 s later."""
    res = run_pipeline(
        run_id="r1_e5", out_base=tmp_path, telemetry_seed=106, telemetry_normal_only=False,
        telemetry_fault_family="battery_voltage_sag", telemetry_onset_step=100,
    )
    s7 = res["stages_by_name"]["stage7_detector_dashboard"]
    assert s7["first_flag_utc"] == "2026-11-27T01:41:00Z"
    assert s7["ground_awareness_utc"] == PASS1_AOS
    assert s7["data_to_awareness_s"] == 7590.0            # 2 h 06 min 30 s

    res6 = run_pipeline(
        run_id="r1_e6b", out_base=tmp_path, telemetry_seed=104, telemetry_normal_only=False,
        telemetry_fault_family="corrupted_frame_burst", telemetry_onset_step=80,
    )
    s6 = res6["stages_by_name"]["stage7_detector_dashboard"]
    assert s6["first_flag_utc"] == "2026-11-27T01:21:00Z"
    assert s6["data_to_awareness_s"] == 8790.0            # 2 h 26 min 30 s


@pytest.mark.parametrize("bad_age", [float("nan"), -5.0, float("inf")])
def test_5_unknown_or_impossible_tle_age_fails_closed(tmp_path: Path, bad_age: float) -> None:
    res = run_pipeline(run_id=f"r1_age_{bad_age}", out_base=tmp_path, tle_age_hours=bad_age)
    assert res["outcome"] == "FAILED"
    assert res["failed_stage"] == "stage1_tle"
    assert res["stages_by_name"]["stage2_windows"]["status"] == "NOT_RUN"


def test_6_mid_pass_outage_keeps_partial_bytes(tmp_path: Path) -> None:
    """Svalbard pass 11:25:30-11:33:00Z (t=41130..41580 s). Outage from t=41220 s: 90 s usable.

    capacity = (5670 - 450 + 90) s * 0.00384 MB/s = 20.3904 MB; 90 s * 0.00384 = 0.3456 MB.
    """
    res = run_pipeline(
        run_id="r1_mid", out_base=tmp_path,
        outages=[{"station": "Svalbard", "start_s": 41220.0, "end_s": 41400.0}],
    )
    tw = res["stages_by_name"]["stage4_twin"]
    assert (tw["scheduled_count"], tw["completed_count"], tw["failed_count"]) == (14, 13, 1)
    assert tw["usable_contact_minutes"] == pytest.approx(88.5, abs=0.01)
    failed = [r for r in csv.DictReader((tmp_path / "r1_mid" / "twin_passes_simulated.csv").open()) if r["state"] != "COMPLETED"]
    assert len(failed) == 1
    assert "STATION_OUTAGE_MID_PASS" in failed[0]["failure_reason"]
    assert failed[0]["usable_time_s"] == "90.00"
    assert "0.3456 MB" in failed[0]["failure_reason"]
    dl = res["stages_by_name"]["stage5_downlink"]
    assert dl["total_capacity_mb"] == pytest.approx(20.3904, abs=1e-4)
    assert dl["hk_delivered_mb"] == pytest.approx(0.5, abs=1e-6)
    assert dl["payload_delivered_mb"] == pytest.approx(19.8904, abs=1e-4)


def test_7_all_three_phases_match_the_scope_numbers(tmp_path: Path) -> None:
    raw = json.loads((REPO_ROOT / "capstone/scope_numbers/raw_output.txt").read_text(encoding="utf-8"))
    assert len(raw["multi_phase_24h"]) >= 3
    for entry in raw["multi_phase_24h"]:
        passes = sum(s["pass_count_24h"] for s in entry["stations"])
        minutes = round(sum(s["total_contact_min_24h"] for s in entry["stations"]), 2)
        res = run_pipeline(run_id=f"r1_raan{int(entry['raan_deg'])}", out_base=tmp_path, raan_deg=entry["raan_deg"])
        assert res["outcome"] == "PASSED", res["failure_reason"]
        s2 = res["stages_by_name"]["stage2_windows"]
        assert s2["total_passes"] == passes
        assert s2["total_contact_min"] == pytest.approx(minutes, abs=0.02)
        cap = res["stages_by_name"]["stage5_downlink"]["total_capacity_mb"]
        assert cap == pytest.approx(minutes * 60.0 * 0.00384, abs=0.01)


def test_8_buffer_eviction_drops_oldest_and_conserves_volume() -> None:
    """24 images of 8 MB arrive before one 94.5 min pass; the 128 MB buffer holds 16, so the oldest 8 (64 MB) go.

    delivered 0.5 hk + 21.2728 payload; backlog = 128 - 21.2728 = 106.7272.
    """
    one_pass = [{"pass_id": "P", "station": "S", "state": "COMPLETED", "usable_time_s": 5670.0,
                 "end_utc": "2026-11-27T23:00:00Z"}]
    q = simulate_downlink_queue(one_pass, num_images=24)
    assert q["payload_dropped_mb"] == pytest.approx(64.0)
    assert q["dropped_images"] == [f"IMG-{i:02d}" for i in range(1, 9)]
    assert q["payload_backlog_mb"] == pytest.approx(106.7272, abs=1e-4)
    assert q["payload_backlog_mb"] <= 128.0
    assert q["payload_generated_mb"] == pytest.approx(
        q["payload_delivered_mb"] + q["payload_dropped_mb"] + q["payload_backlog_mb"], abs=1e-3
    )
    assert q["hk_delivered_mb"] == pytest.approx(0.5, abs=1e-6)       # housekeeping is never evicted
    q6 = simulate_downlink_queue(one_pass, num_images=6)
    assert q6["payload_dropped_mb"] == 0.0


def test_9_chunk_size_is_recorded_but_not_modelled() -> None:
    """Pins the documented behaviour: resume is byte-exact, so chunk_size_mb does not change the result."""
    one_pass = [{"pass_id": "P", "station": "S", "state": "COMPLETED", "usable_time_s": 5670.0,
                 "end_utc": "2026-11-27T23:00:00Z"}]
    a = simulate_downlink_queue(one_pass, chunk_size_mb=0.25)
    b = simulate_downlink_queue(one_pass, chunk_size_mb=3.0)
    assert a["payload_delivered_mb"] == b["payload_delivered_mb"]
    assert math.isclose(a["payload_delivered_mb"], 21.2728, abs_tol=1e-4)
