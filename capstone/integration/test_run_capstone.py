"""End-to-end integration tests E1-E7 written against EXPECTED.md before run_capstone.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

INT_DIR = Path(__file__).resolve().parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

from run_capstone import run_pipeline  # noqa: E402


def test_e1_nominal_day_raan45(tmp_path: Path) -> None:
    res = run_pipeline(
        run_id="E1_test",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )
    assert res["outcome"] == "PASSED"
    assert res["stages_by_name"]["stage2_windows"]["total_passes"] == 14
    assert res["stages_by_name"]["stage2_windows"]["total_contact_min"] == 94.5
    assert res["stages_by_name"]["stage4_twin"]["completed_count"] == 14
    assert res["stages_by_name"]["stage4_twin"]["failed_count"] == 0

    dl = res["stages_by_name"]["stage5_downlink"]
    assert dl["total_capacity_mb"] == pytest.approx(21.7728, abs=1e-4)
    assert dl["hk_delivered_mb"] == pytest.approx(0.50, abs=1e-6)
    assert dl["hk_backlog_mb"] == 0.0
    assert dl["payload_delivered_mb"] == pytest.approx(21.2728, abs=1e-4)
    assert dl["payload_backlog_mb"] == pytest.approx(26.7272, abs=1e-4)
    assert dl["payload_dropped_mb"] == 0.0
    assert dl["completed_images"] == 2

    tlm = res["stages_by_name"]["stage7_detector_dashboard"]
    assert tlm["detector_ran"] is True
    assert tlm["flag_count"] == 0
    assert tlm["domain"] == "none"
    assert tlm["dashboard_overall_level"] == "success"
    assert tlm["dashboard_freshness"] == "FRESH"


def test_e2_stale_tle_49h_vs_47h(tmp_path: Path) -> None:
    fresh = run_pipeline(
        run_id="E2_fresh47",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=47.0,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )
    assert fresh["outcome"] == "PASSED"
    assert fresh["stages_by_name"]["stage2_windows"]["tle_stale"] is False
    assert fresh["stages_by_name"]["stage3_schedule"]["safety_margin_s"] == 0.0
    assert fresh["stages_by_name"]["stage4_twin"]["usable_contact_minutes"] == 94.5

    stale = run_pipeline(
        run_id="E2_stale49",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=49.0,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )
    assert stale["outcome"] == "PASSED"
    assert stale["stages_by_name"]["stage2_windows"]["tle_stale"] is True
    assert stale["stages_by_name"]["stage3_schedule"]["policy"] == "P4a_margin_15s"
    assert stale["stages_by_name"]["stage3_schedule"]["safety_margin_s"] == 15.0
    assert stale["stages_by_name"]["stage4_twin"]["usable_contact_minutes"] == 87.5
    dl = stale["stages_by_name"]["stage5_downlink"]
    assert dl["total_capacity_mb"] == pytest.approx(20.16, abs=1e-4)
    assert dl["hk_delivered_mb"] == pytest.approx(0.50, abs=1e-6)
    assert dl["payload_delivered_mb"] == pytest.approx(19.66, abs=1e-4)
    assert dl["payload_backlog_mb"] == pytest.approx(28.34, abs=1e-4)


def test_e3_station_outage_svalbard(tmp_path: Path) -> None:
    outages = [{"station": "Svalbard", "start_s": 39600.0, "end_s": 48600.0}]  # 11:00Z to 13:30Z
    res = run_pipeline(
        run_id="E3_outage",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        outages=outages,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )
    assert res["outcome"] == "PASSED"
    tw = res["stages_by_name"]["stage4_twin"]
    assert tw["scheduled_count"] == 14
    assert tw["completed_count"] == 12
    assert tw["failed_count"] == 2
    assert tw["completed_count"] + tw["failed_count"] == tw["scheduled_count"]
    assert tw["lost_contact_minutes"] == pytest.approx(14.83, abs=0.01)
    assert tw["usable_contact_minutes"] == pytest.approx(79.67, abs=0.01)

    dl = res["stages_by_name"]["stage5_downlink"]
    assert dl["total_capacity_mb"] == pytest.approx(18.3552, abs=1e-4)
    assert dl["hk_delivered_mb"] == pytest.approx(0.50, abs=1e-6)
    assert dl["payload_delivered_mb"] == pytest.approx(17.8552, abs=1e-4)
    assert dl["payload_backlog_mb"] == pytest.approx(30.1448, abs=1e-4)


def test_e4_half_link_rate_preserves_housekeeping_req_o2(tmp_path: Path) -> None:
    res = run_pipeline(
        run_id="E4_half_rate",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        downlink_rate_kbps=19.2,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )
    assert res["outcome"] == "PASSED"
    dl = res["stages_by_name"]["stage5_downlink"]
    assert dl["total_capacity_mb"] == pytest.approx(10.8864, abs=1e-4)
    assert dl["hk_delivered_mb"] == pytest.approx(0.50, abs=1e-6)
    assert dl["hk_backlog_mb"] == 0.0
    assert dl["payload_delivered_mb"] == pytest.approx(10.3864, abs=1e-4)
    assert dl["payload_backlog_mb"] == pytest.approx(37.6136, abs=1e-4)
    assert dl["completed_images"] == 1


def test_e5_spacecraft_fault_during_pass(tmp_path: Path) -> None:
    res = run_pipeline(
        run_id="E5_sc_fault",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        telemetry_seed=106,
        telemetry_normal_only=False,
        telemetry_fault_family="battery_voltage_sag",
        telemetry_onset_step=100,
    )
    assert res["outcome"] == "PASSED"
    tlm = res["stages_by_name"]["stage7_detector_dashboard"]
    assert tlm["detector_ran"] is True
    assert tlm["pass_id"] == "PASS-001"
    assert tlm["flag_count"] > 0
    assert tlm["domain"] == "spacecraft"
    assert "out_of_range:batt_v" in tlm["first_reasons"]
    assert tlm["dashboard_overall_level"] == "error"


def test_e6_ground_chain_burst_during_pass(tmp_path: Path) -> None:
    res = run_pipeline(
        run_id="E6_ground_burst",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        telemetry_seed=104,
        telemetry_normal_only=False,
        telemetry_fault_family="corrupted_frame_burst",
        telemetry_onset_step=80,
    )
    assert res["outcome"] == "PASSED"
    tlm = res["stages_by_name"]["stage7_detector_dashboard"]
    assert tlm["detector_ran"] is True
    assert tlm["pass_id"] == "PASS-001"
    assert tlm["flag_count"] > 0
    assert tlm["domain"] == "ground_chain"
    assert "spacecraft" not in tlm["domain"]
    assert "ground_link_crc_drop" in tlm["first_reasons"]
    summary_text = json.dumps(tlm["assistant_no_key_summary"]).lower()
    assert "ground_chain" in summary_text
    assert "spacecraft fault" not in summary_text


def test_e7_broken_stage_stops_and_writes_failed_manifest(tmp_path: Path) -> None:
    res = run_pipeline(
        run_id="E7_broken",
        out_base=tmp_path,
        raan_deg=45.0,
        tle_age_hours=6.0,
        inject_missing_windows_before_schedule=True,
    )
    assert res["outcome"] == "FAILED"
    assert res["failed_stage"] == "stage3_schedule"
    assert res["failure_reason"]
    assert res["stages_by_name"]["stage4_twin"]["status"] == "NOT_RUN"
    assert res["stages_by_name"]["stage7_detector_dashboard"]["status"] == "NOT_RUN"
    assert "no alarm" not in json.dumps(res).lower()

    manifest_path = tmp_path / "E7_broken" / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["outcome"] == "FAILED"
    assert manifest["failed_stage"] == "stage3_schedule"
