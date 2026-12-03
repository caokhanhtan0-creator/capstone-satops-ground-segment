#!/usr/bin/env python3
"""Part C: Experiment runner executing all policies across all fixed scenarios and logging metrics."""
from __future__ import annotations

import csv
import json
import os
import sys
from dataclasses import asdict
from typing import Any

TWIN_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TWIN_DIR)
FLEET_DIR = os.path.join(REPO_ROOT, "fleet-scheduling")
for p in (TWIN_DIR, FLEET_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from policies import POLICIES, PolicySpec, apply_plan_to_twin  # noqa: E402
from scheduler import load_windows_csv, schedule_fleet  # noqa: E402
from twin import GroundNetworkTwin  # noqa: E402

DEFAULT_WINDOWS_CSV = os.path.join(FLEET_DIR, "windows.csv")
DEFAULT_SCENARIOS_JSON = os.path.join(TWIN_DIR, "scenarios", "scenarios.json")
DEFAULT_RESULTS_DIR = os.path.join(TWIN_DIR, "results")


def _active_future_plan_signatures(twin: GroundNetworkTwin, from_time_s: float) -> set[tuple[str, int, str, float, float]]:
    """Return canonical signatures of RESERVED/EXECUTING/COMPLETED bookings starting >= from_time_s."""
    sigs: set[tuple[str, int, str, float, float]] = set()
    for r in twin.reservations.values():
        if r.state in ("RESERVED", "EXECUTING", "COMPLETED") and r.start_s >= from_time_s - 1e-9:
            sigs.add((r.station, r.antenna_id, r.satellite, round(r.start_s, 3), round(r.end_s, 3)))
    return sigs


def run_single_simulation(
    scenario: dict[str, Any],
    spec: PolicySpec,
    windows_csv: str = DEFAULT_WINDOWS_CSV,
    horizon_s: float = 86400.0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run one (scenario, policy) pair in a fresh GroundNetworkTwin and return (metrics_row, event_log)."""
    sc_csv = os.path.join(REPO_ROOT, scenario["windows_csv"]) if scenario.get("windows_csv") else windows_csv
    twin = GroundNetworkTwin.from_windows_csv(sc_csv)
    twin.set_prediction_error(float(scenario.get("prediction_error_s", 0.0)))

    # Initial plan at t = 0.0 s
    apply_plan_to_twin(twin, spec, known_offline_stations=set())

    # Collect discrete event trigger times during the 24h day
    trigger_times: set[float] = {float(horizon_s)}
    outages_by_start: dict[float, list[dict[str, Any]]] = {}
    outages_by_end: dict[float, list[dict[str, Any]]] = {}
    urgents_by_time: dict[float, list[dict[str, Any]]] = {}

    for out in scenario.get("outages", []):
        s_t = float(out["start_s"])
        e_t = float(out["end_s"])
        trigger_times.add(s_t)
        trigger_times.add(e_t)
        outages_by_start.setdefault(s_t, []).append(out)
        outages_by_end.setdefault(e_t, []).append(out)

    for urg in scenario.get("urgent_requests", []):
        u_t = float(urg["trigger_s"])
        trigger_times.add(u_t)
        urgents_by_time.setdefault(u_t, []).append(urg)

    # Allow passes with AOS < 86400s and LOS up to +30 min (88200s) to finish (matches Session 28 boundary rule)
    sim_end_s = max(float(horizon_s), max((w.end_s for w in twin.windows), default=float(horizon_s)))
    trigger_times.add(sim_end_s)

    known_offline: set[str] = set()
    real_reservations_changed = 0

    for t_next in sorted(t for t in trigger_times if t >= 0.0):
        twin.advance_to(t_next)
        need_replan = False

        for out in outages_by_end.get(t_next, []):
            known_offline.discard(out["station"])
            if spec.dynamic_replan:
                need_replan = True

        for out in outages_by_start.get(t_next, []):
            twin.inject_station_outage(
                station=out["station"],
                start_s=float(out["start_s"]),
                end_s=float(out["end_s"]),
            )
            known_offline.add(out["station"])
            if spec.dynamic_replan:
                need_replan = True

        for urg in urgents_by_time.get(t_next, []):
            twin.inject_urgent_request(
                satellite=urg["satellite"],
                extra_backlog_mb=float(urg["extra_backlog_mb"]),
                new_max_pass_backlog_mb=float(urg["new_max_pass_backlog_mb"]),
                new_priority_weight=float(urg["new_priority_weight"]),
            )
            if spec.dynamic_replan:
                need_replan = True

        if need_replan and t_next < horizon_s - 1e-9:
            before_sigs = _active_future_plan_signatures(twin, from_time_s=t_next)
            apply_plan_to_twin(twin, spec, known_offline_stations=known_offline)
            after_sigs = _active_future_plan_signatures(twin, from_time_s=t_next)
            real_reservations_changed += len(before_sigs ^ after_sigs)

    m = twin.summary_metrics(horizon_end_s=horizon_s)

    # Raw churn (cancel-all + re-reserve) vs real plan diff (F13)
    cancelled_after_init = sum(
        1 for e in twin.event_log if e.sim_time_s > 0.0 and e.event_type == "RESERVATION_CANCELLED"
    )
    added_after_init = sum(
        1 for e in twin.event_log if e.sim_time_s > 0.0 and e.event_type == "RESERVATION_RESERVED"
    )
    raw_churn = cancelled_after_init + added_after_init

    # Actionable latency across the 4 polar science satellites (excluding ISS which has only 5 passes/day for 200 MB) (F9)
    per_sat_lat = m["per_satellite_latency_min"]
    polar_lats = [v for k, v in per_sat_lat.items() if k != "ISS (ZARYA)"]
    polar_fleet_latency_min = round(max(polar_lats) if polar_lats else 0.0, 2)
    iss_latency_min = round(per_sat_lat.get("ISS (ZARYA)", 0.0), 2)

    row: dict[str, Any] = {
        "scenario_id": scenario["scenario_id"],
        "scenario_name": scenario["name"],
        "scenario_group": scenario.get("group", "original"),
        "policy_id": spec.policy_id,
        "policy_label": spec.label,
        "total_data_delivered_mb": m["total_data_delivered_mb"],
        "total_data_delivered_mbit": m["total_data_delivered_mbit"],
        "total_delivered_value": m["total_delivered_value"],
        "windows_served": m["windows_completed"],
        "windows_failed": m["windows_failed"],
        "windows_cancelled": m["windows_cancelled"],
        "windows_rejected": m["windows_rejected"],
        "polar_fleet_latency_min": polar_fleet_latency_min,
        "iss_latency_min": iss_latency_min,
        "oldest_undelivered_age_min": m["oldest_undelivered_age_min"],
        "real_reservations_changed": real_reservations_changed,
        "raw_cancellations_and_rebookings": raw_churn,
        "event_log_entries": m["event_log_entries"],
        "per_satellite_latency_min": per_sat_lat,
    }
    raw_log = [asdict(entry) for entry in twin.event_log]
    return row, raw_log


def verify_sanity_checks(rows: list[dict[str, Any]], windows_csv: str = DEFAULT_WINDOWS_CSV) -> dict[str, Any]:
    """Enforce Session 30 Section 5 sanity checks against Session 28 scheduler.py."""
    s1_by_pol = {r["policy_id"]: r for r in rows if r["scenario_id"] == "S1_normal_day"}
    p1 = s1_by_pol["P1_count_first"]
    p2 = s1_by_pol["P2_value_first"]
    p3 = s1_by_pol["P3_best_value"]

    assert p1["windows_served"] >= p2["windows_served"], "Sanity check failed: P1 served fewer windows than P2 on S1"
    assert p3["total_delivered_value"] >= p2["total_delivered_value"], "Sanity check failed: P3 value < P2 on S1"

    # Exact match with Session 28 scheduler.py predictions on S1 (no failures, no prediction error)
    s28_wins = load_windows_csv(windows_csv)
    for pol_id, s28_strat in [
        ("P1_count_first", "earliest_finish"),
        ("P2_value_first", "greedy_value"),
        ("P3_best_value", "weighted_dp"),
    ]:
        s28_res = schedule_fleet(s28_wins, strategy=s28_strat)
        twin_res = s1_by_pol[pol_id]
        assert twin_res["windows_served"] == s28_res["served_count"], (
            f"Mismatch served count for {pol_id}: twin={twin_res['windows_served']} vs s28={s28_res['served_count']}"
        )
        assert abs(twin_res["total_data_delivered_mb"] - s28_res["total_assumed_data_mb"]) < 1e-2, (
            f"Mismatch data MB for {pol_id}: twin={twin_res['total_data_delivered_mb']} vs s28={s28_res['total_assumed_data_mb']}"
        )
        assert abs(twin_res["total_delivered_value"] - s28_res["total_value"]) < 1e-2, (
            f"Mismatch value for {pol_id}: twin={twin_res['total_delivered_value']} vs s28={s28_res['total_value']}"
        )

    # Also verify S8 separates Greedy P2 from DP P3
    s8_by_pol = {r["policy_id"]: r for r in rows if r["scenario_id"] == "S8_greedy_trap_pattern"}
    s8_separated = False
    if s8_by_pol:
        assert s8_by_pol["P3_best_value"]["total_delivered_value"] > s8_by_pol["P2_value_first"]["total_delivered_value"]
        s8_separated = True

    return {
        "p1_vs_p2_served_ok": True,
        "p3_vs_p2_value_ok": True,
        "exact_match_with_session28_scheduler_on_s1": True,
        "s8_separates_dp_from_greedy": s8_separated,
        "s1_p3_data_mb": p3["total_data_delivered_mb"],
        "s1_p3_value": p3["total_delivered_value"],
    }


def run_all_experiments(
    scenarios_path: str = DEFAULT_SCENARIOS_JSON,
    windows_csv: str = DEFAULT_WINDOWS_CSV,
    results_dir: str = DEFAULT_RESULTS_DIR,
) -> dict[str, Any]:
    os.makedirs(os.path.join(results_dir, "logs"), exist_ok=True)
    spec_doc = json.load(open(scenarios_path, encoding="utf-8"))
    horizon_s = float(spec_doc.get("horizon_s", 86400.0))

    all_rows: list[dict[str, Any]] = []
    for sc in spec_doc["scenarios"]:
        for pol in POLICIES:
            row, raw_log = run_single_simulation(sc, pol, windows_csv=windows_csv, horizon_s=horizon_s)
            all_rows.append(row)
            log_path = os.path.join(results_dir, "logs", f"{sc['scenario_id']}__{pol.policy_id}.json")
            with open(log_path, "w", encoding="utf-8") as lf:
                json.dump(raw_log, lf, indent=2)

    sanity = verify_sanity_checks(all_rows, windows_csv=windows_csv)

    csv_fields = [
        "scenario_id", "scenario_name", "scenario_group", "policy_id", "policy_label",
        "total_data_delivered_mb", "total_data_delivered_mbit", "total_delivered_value",
        "windows_served", "windows_failed", "windows_cancelled", "windows_rejected",
        "polar_fleet_latency_min", "iss_latency_min", "oldest_undelivered_age_min",
        "real_reservations_changed", "raw_cancellations_and_rebookings", "event_log_entries",
    ]
    csv_out_path = os.path.join(results_dir, "results_table.csv")
    with open(csv_out_path, "w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)

    summary_out = {
        "scenarios_file": os.path.relpath(scenarios_path, REPO_ROOT),
        "windows_csv": os.path.relpath(windows_csv, REPO_ROOT),
        "total_runs": len(all_rows),
        "sanity_checks": sanity,
        "results": all_rows,
    }
    json_out_path = os.path.join(results_dir, "results_summary.json")
    with open(json_out_path, "w", encoding="utf-8") as jf:
        json.dump(summary_out, jf, indent=2)

    return summary_out


if __name__ == "__main__":
    out = run_all_experiments()
    print("Sanity checks:", json.dumps(out["sanity_checks"], indent=2))
    print(f"Completed {out['total_runs']} simulation runs. Summary table:")
    header = f"{'Scenario':<22} | {'Policy':<21} | {'Data(MB)':>8} | {'Value':>8} | {'Srv':>3} | {'Fail':>4} | {'PolLat':>6} | {'RealChg':>7} | {'RawChg':>6}"
    print(header)
    print("-" * len(header))
    for r in out["results"]:
        print(
            f"{r['scenario_id']:<22} | {r['policy_id']:<21} | {r['total_data_delivered_mb']:>8.2f} | "
            f"{r['total_delivered_value']:>8.2f} | {r['windows_served']:>3} | {r['windows_failed']:>4} | "
            f"{r['polar_fleet_latency_min']:>6.1f} | {r['real_reservations_changed']:>7} | {r['raw_cancellations_and_rebookings']:>6}"
        )
