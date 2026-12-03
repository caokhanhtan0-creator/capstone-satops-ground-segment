"""Stage-level verification and known-answer tests for Session 33 integration components."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
INT_DIR = Path(__file__).resolve().parent
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

from adapters.scheduler_adapter import run_scheduler_adapter  # noqa: E402
from adapters.twin_adapter import run_twin_adapter  # noqa: E402
from downlink_budget import pass_capacity_mb, simulate_downlink_queue  # noqa: E402
from predict_capstone_windows import build_standin_tle, predict_windows  # noqa: E402


def test_windows_raan45_matches_scope_raw_output(tmp_path: Path) -> None:
    raw = json.loads((REPO_ROOT / "capstone/scope_numbers/raw_output.txt").read_text(encoding="utf-8"))
    expected_phase = raw["skyfield_24h_propagation"]

    cfg = build_standin_tle(raan_deg=45.0, tle_age_hours=6.0)
    out_csv = tmp_path / "windows_raan45.csv"
    summary = predict_windows(cfg, out_csv)

    assert summary["total_passes"] == expected_phase["total_passes_across_stations_24h"] == 14
    assert summary["total_contact_min"] == expected_phase["total_contact_min_across_stations_24h"] == 94.5
    for st_info in expected_phase["stations"]:
        st = st_info["station"]
        assert summary["per_station_passes"][st] == st_info["pass_count_24h"]
        assert summary["per_station_contact_min"][st] == st_info["total_contact_min_24h"]


def test_downlink_known_answer_single_pass_and_raan45_day() -> None:
    # Known answer 1: 7.5 min (450 s) pass at 38.4 kbps, 0.80 efficiency = 1.728 MB
    assert pass_capacity_mb(450.0, rate_kbps=38.4, efficiency=0.80) == pytest.approx(1.728, abs=1e-6)

    # Known answer 2: 94.50 min (5670 s) total RAAN 45 contact = 21.7728 MB (21.77 MB rounded)
    passes = [{"pass_id": "P_FULL", "station": "Svalbard", "state": "COMPLETED", "usable_time_s": 5670.0, "end_utc": "2026-11-27T23:00:00Z"}]
    res = simulate_downlink_queue(passes, rate_kbps=38.4, efficiency=0.80)
    assert res["total_capacity_mb"] == pytest.approx(21.7728, abs=1e-4)
    assert round(res["total_delivered_mb"], 2) == 21.77
    assert res["hk_delivered_mb"] == pytest.approx(0.50, abs=1e-6)
    assert res["hk_backlog_mb"] == 0.0
    assert res["payload_delivered_mb"] == pytest.approx(21.2728, abs=1e-4)
    assert res["completed_images"] == 2
    assert res["partial_image_progress_mb"] == pytest.approx(5.2728, abs=1e-4)
    assert res["payload_backlog_mb"] == pytest.approx(26.7272, abs=1e-4)


def test_scheduler_and_twin_adapters_end_to_end_stage_chain(tmp_path: Path) -> None:
    cfg = build_standin_tle(raan_deg=45.0, tle_age_hours=6.0)
    win_csv = tmp_path / "windows_capstone_simulated.csv"
    predict_windows(cfg, win_csv)

    sched_json = tmp_path / "schedule_simulated.json"
    sched = run_scheduler_adapter(win_csv, sched_json, tle_stale=False)
    assert sched["served_count"] == 14
    assert sched["total_contact_minutes"] == 94.5

    passes_csv = tmp_path / "twin_passes_simulated.csv"
    log_json = tmp_path / "twin_event_log_simulated.json"
    twin_res = run_twin_adapter(win_csv, sched_json, passes_csv, log_json)
    assert twin_res["completed_count"] == 14
    assert twin_res["failed_count"] == 0
    assert twin_res["usable_contact_minutes"] == 94.5
