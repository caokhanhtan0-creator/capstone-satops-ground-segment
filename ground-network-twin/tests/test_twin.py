"""Unit tests for ground-network-twin/twin.py (written before implementation per Part B)."""
from __future__ import annotations

import os
import sys

TWIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TWIN_DIR not in sys.path:
    sys.path.insert(0, TWIN_DIR)

from twin import CONFIG, GroundNetworkTwin  # noqa: E402


def _make_basic_twin(setup_s: float = 0.0, teardown_s: float = 0.0, lead_time_s: float = 60.0, error_s: float = 0.0) -> GroundNetworkTwin:
    cfg = dict(CONFIG)
    cfg["default_setup_time_s"] = setup_s
    cfg["default_teardown_time_s"] = teardown_s
    cfg["default_lead_time_s"] = lead_time_s
    cfg["default_prediction_error_s"] = error_s
    twin = GroundNetworkTwin(config=cfg)
    twin.register_station("Hanoi", antennas=1, setup_time_s=setup_s, teardown_time_s=teardown_s)
    twin.register_satellite("SAT-1", downlink_rate_mbps=1.0, max_pass_backlog_mb=500.0, priority_weight=1.0)
    twin.register_satellite("SAT-2", downlink_rate_mbps=1.0, max_pass_backlog_mb=500.0, priority_weight=1.0)
    return twin


def test_overlap_rejection():
    """Known Case 1: Two overlapping reservations on one antenna -> second rejected naming OVERLAP_RULE."""
    twin = _make_basic_twin(setup_s=0.0, teardown_s=0.0, lead_time_s=60.0)
    r1 = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=600.0, end_s=1200.0)
    assert r1.state == "RESERVED"

    r2 = twin.request_reservation(satellite="SAT-2", station="Hanoi", start_s=900.0, end_s=1500.0)
    assert r2.state == "REJECTED"
    assert r2.rejection_reason is not None
    assert "OVERLAP_RULE" in r2.rejection_reason

    # Verify log records the rejection and rule name
    rej_logs = [e for e in twin.event_log if e.event_type == "RESERVATION_REJECTED"]
    assert len(rej_logs) == 1
    assert "OVERLAP_RULE" in rej_logs[0].detail


def test_lead_time_rejection():
    """Known Case 2: Reservation starting sooner than lead_time_s is rejected naming LEAD_TIME_RULE."""
    twin = _make_basic_twin(lead_time_s=300.0)
    twin.advance_to(1000.0)

    # Starts at 1200.0 -> only 200.0 s lead time (< 300.0 s required)
    r = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=1200.0, end_s=1800.0)
    assert r.state == "REJECTED"
    assert r.rejection_reason is not None
    assert "LEAD_TIME_RULE" in r.rejection_reason


def test_prediction_error_and_setup_formula():
    """Known Case 3: 600 s window, e=20 s, setup=30 s, rate=1 Mbit/s -> 530 Mbit delivered."""
    twin = _make_basic_twin(setup_s=30.0, teardown_s=0.0, lead_time_s=60.0, error_s=20.0)
    r = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=600.0, end_s=1200.0)
    assert r.state == "RESERVED"

    twin.advance_to(1300.0)
    assert r.state == "COMPLETED"
    assert abs(r.usable_time_s - 530.0) < 1e-6
    assert abs(r.delivered_data_mbit - 530.0) < 1e-6
    assert abs(r.delivered_data_mb - 66.25) < 1e-6


def test_station_failure_mid_pass():
    """Known Case 4: Station fails during pass -> ends FAILED, delivers partial data, logs failure time."""
    twin = _make_basic_twin(setup_s=0.0, teardown_s=0.0, lead_time_s=60.0, error_s=0.0)
    r = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=1000.0, end_s=1600.0)
    assert r.state == "RESERVED"

    # Advance into pass execution, then fail station at t_fail = 1250.0 s (250 s into the 600 s pass)
    twin.advance_to(1100.0)
    assert r.state == "EXECUTING"

    twin.inject_station_outage(station="Hanoi", start_s=1250.0, end_s=3000.0)
    twin.advance_to(1700.0)

    assert r.state == "FAILED"
    assert r.failure_time_s == 1250.0
    assert abs(r.usable_time_s - 250.0) < 1e-6
    assert abs(r.delivered_data_mbit - 250.0) < 1e-6
    assert abs(r.delivered_data_mb - 31.25) < 1e-6

    fail_logs = [e for e in twin.event_log if e.reservation_id == r.reservation_id and e.to_state == "FAILED"]
    assert len(fail_logs) == 1
    assert fail_logs[0].sim_time_s == 1250.0


def test_double_cancel_idempotent():
    """Known Case 5: Cancelling a reservation twice does not crash and does not change log on second call."""
    twin = _make_basic_twin(lead_time_s=60.0)
    r = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=600.0, end_s=1200.0)
    assert r.state == "RESERVED"

    ok1 = twin.cancel_reservation(r.reservation_id)
    assert ok1 is True
    assert r.state == "CANCELLED"
    log_len_after_first = len(twin.event_log)

    ok2 = twin.cancel_reservation(r.reservation_id)
    assert ok2 is False
    assert r.state == "CANCELLED"
    assert len(twin.event_log) == log_len_after_first


def test_nominal_lifecycle_and_windows_csv():
    """Verify full REQUESTED->RESERVED->EXECUTING->COMPLETED lifecycle and loading Session 28 windows.csv."""
    assert "assumptions_note" in CONFIG
    twin = _make_basic_twin(setup_s=0.0, teardown_s=0.0, lead_time_s=60.0, error_s=0.0)

    # Adjacent half-open windows [600, 1200) and [1200, 1800) must not conflict
    r1 = twin.request_reservation(satellite="SAT-1", station="Hanoi", start_s=600.0, end_s=1200.0)
    r2 = twin.request_reservation(satellite="SAT-2", station="Hanoi", start_s=1200.0, end_s=1800.0)
    assert r1.state == "RESERVED"
    assert r2.state == "RESERVED"

    twin.advance_to(800.0)
    assert r1.state == "EXECUTING"
    assert r2.state == "RESERVED"

    twin.advance_to(1300.0)
    assert r1.state == "COMPLETED"
    assert r2.state == "EXECUTING"

    twin.advance_to(2000.0)
    assert r2.state == "COMPLETED"

    # Load Session 28 windows.csv
    repo_root = os.path.dirname(TWIN_DIR)
    csv_path = os.path.join(repo_root, "fleet-scheduling", "windows.csv")
    twin_full = GroundNetworkTwin.from_windows_csv(csv_path)
    assert len(twin_full.windows) == 83
    assert set(twin_full.stations.keys()) == {"Hanoi", "Nairobi", "Svalbard"}


def test_runner_sanity_and_committed_results():
    """Verify runner sanity checks on S1 and consistency of committed results_table.csv & TWIN_COMPARISON.md."""
    import csv
    import json
    from runner import verify_sanity_checks

    repo_root = os.path.dirname(TWIN_DIR)
    csv_path = os.path.join(repo_root, "fleet-scheduling", "windows.csv")
    res_csv_path = os.path.join(TWIN_DIR, "results", "results_table.csv")
    res_json_path = os.path.join(TWIN_DIR, "results", "results_summary.json")
    comp_md_path = os.path.join(TWIN_DIR, "TWIN_COMPARISON.md")

    rows = list(csv.DictReader(open(res_csv_path, encoding="utf-8")))
    assert len(rows) == 48

    # Convert numeric fields to run verify_sanity_checks directly on committed CSV rows
    typed_rows = []
    for r in rows:
        typed_rows.append({
            **r,
            "windows_served": int(r["windows_served"]),
            "total_data_delivered_mb": float(r["total_data_delivered_mb"]),
            "total_delivered_value": float(r["total_delivered_value"]),
        })
    sanity = verify_sanity_checks(typed_rows, windows_csv=csv_path)
    assert sanity["exact_match_with_session28_scheduler_on_s1"] is True

    summary_doc = json.load(open(res_json_path, encoding="utf-8"))
    assert summary_doc["total_runs"] == 48
    assert os.path.getsize(comp_md_path) > 5000
