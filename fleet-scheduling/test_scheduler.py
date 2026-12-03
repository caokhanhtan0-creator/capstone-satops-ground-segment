"""Unit tests for fleet-scheduling/scheduler.py (written before implementation)."""
from __future__ import annotations

import os
import sys

FLEET_DIR = os.path.dirname(os.path.abspath(__file__))
if FLEET_DIR not in sys.path:
    sys.path.insert(0, FLEET_DIR)

from scheduler import (  # noqa: E402
    CONFIG,
    earliest_finish_first,
    greedy_by_value,
    load_windows_csv,
    max_overlap_depth,
    schedule_fleet,
    weighted_interval_dp,
)


def _win(wid: str, start_min: float, end_min: float, value: float = 1.0, station: str = "Hanoi", sat: str = "SAT-A"):
    return {
        "window_id": wid,
        "satellite": sat,
        "station": station,
        "start_s": start_min * 60.0,
        "end_s": end_min * 60.0,
        "duration_min": end_min - start_min,
        "max_el_deg": 45.0,
        "value": value,
    }


def test_case1_unweighted_earliest_finish_and_depth():
    # Session 28 Section 3 Case 1: A 0-10, B 5-15, C 12-20, D 18-25 -> 2 with 1 antenna, depth = 2
    windows = [
        _win("A", 0, 10, value=1.0),
        _win("B", 5, 15, value=1.0),
        _win("C", 12, 20, value=1.0),
        _win("D", 18, 25, value=1.0),
    ]
    chosen = earliest_finish_first(windows, setup_teardown_s=0.0)
    assert len(chosen) == 2
    assert [w["window_id"] for w in chosen] == ["A", "C"]
    assert max_overlap_depth(windows, setup_teardown_s=0.0) == {"Hanoi": 2}


def test_case2_weighted_greedy_vs_dp():
    # Session 28 Section 3 Case 2: W1 0-10 (5), W2 8-18 (9), W3 12-22 (5) -> greedy=9, DP=10
    windows = [
        _win("W1", 0, 10, value=5.0),
        _win("W2", 8, 18, value=9.0),
        _win("W3", 12, 22, value=5.0),
    ]
    greedy_chosen = greedy_by_value(windows, setup_teardown_s=0.0)
    dp_chosen = weighted_interval_dp(windows, setup_teardown_s=0.0)

    assert sum(w["value"] for w in greedy_chosen) == 9.0
    assert [w["window_id"] for w in greedy_chosen] == ["W2"]

    assert sum(w["value"] for w in dp_chosen) == 10.0
    assert [w["window_id"] for w in dp_chosen] == ["W1", "W3"]


def test_half_open_touching_intervals_do_not_conflict():
    windows = [
        _win("P1", 0, 10, value=4.0),
        _win("P2", 10, 20, value=6.0),
    ]
    assert len(earliest_finish_first(windows, setup_teardown_s=0.0)) == 2
    assert len(greedy_by_value(windows, setup_teardown_s=0.0)) == 2
    assert len(weighted_interval_dp(windows, setup_teardown_s=0.0)) == 2
    assert max_overlap_depth(windows, setup_teardown_s=0.0) == {"Hanoi": 1}


def test_empty_window_list():
    assert earliest_finish_first([]) == []
    assert greedy_by_value([]) == []
    assert weighted_interval_dp([]) == []
    assert max_overlap_depth([]) == {}


def test_identical_windows_same_station():
    windows = [
        _win("DUP1", 5, 15, value=7.0, sat="SAT-1"),
        _win("DUP2", 5, 15, value=7.0, sat="SAT-2"),
        _win("DUP3", 5, 15, value=7.0, sat="SAT-3"),
    ]
    assert len(earliest_finish_first(windows, setup_teardown_s=0.0)) == 1
    assert len(greedy_by_value(windows, setup_teardown_s=0.0)) == 1
    assert len(weighted_interval_dp(windows, setup_teardown_s=0.0)) == 1
    assert max_overlap_depth(windows, setup_teardown_s=0.0) == {"Hanoi": 3}


def test_multi_station_independence_and_real_windows_csv():
    # Overlapping passes at different stations do not conflict
    multi = [
        _win("H1", 0, 10, value=5.0, station="Hanoi"),
        _win("N1", 2, 12, value=8.0, station="Nairobi"),
    ]
    res = schedule_fleet(multi, strategy="weighted_dp", setup_teardown_s=0.0)
    assert res["served_count"] == 2
    assert res["dropped_count"] == 0
    assert res["total_value"] == 13.0

    # Real predicted windows.csv sanity & DP >= Greedy guarantee
    csv_path = os.path.join(FLEET_DIR, "windows.csv")
    assert os.path.exists(csv_path)
    assert "assumptions_note" in CONFIG
    real_wins = load_windows_csv(csv_path)
    assert len(real_wins) > 0

    r_eff = schedule_fleet(real_wins, strategy="earliest_finish")
    r_grd = schedule_fleet(real_wins, strategy="greedy_value")
    r_dp = schedule_fleet(real_wins, strategy="weighted_dp")

    assert r_eff["served_count"] >= r_grd["served_count"]
    assert r_dp["total_value"] >= r_grd["total_value"]
    assert r_dp["served_count"] + r_dp["dropped_count"] == len(real_wins)
