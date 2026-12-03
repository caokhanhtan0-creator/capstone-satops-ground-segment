#!/usr/bin/env python3
"""Part C: Scheduling policy wrappers reusing Session 28 fleet-scheduling/scheduler.py."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Any

TWIN_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TWIN_DIR)
FLEET_DIR = os.path.join(REPO_ROOT, "fleet-scheduling")
if FLEET_DIR not in sys.path:
    sys.path.insert(0, FLEET_DIR)

from scheduler import (  # noqa: E402
    earliest_finish_first,
    greedy_by_value,
    weighted_interval_dp,
)
from twin import GroundNetworkTwin  # noqa: E402

# Fixed safety margins chosen BEFORE running the scenario comparison (avoid tuning trap)
SAFETY_MARGIN_1_S = 15.0  # ASSUMPTION: 15 s safety buffer trimmed from each end before planning
SAFETY_MARGIN_2_S = 30.0  # ASSUMPTION: 30 s safety buffer trimmed from each end before planning


@dataclass(frozen=True)
class PolicySpec:
    policy_id: str
    label: str
    method: str
    margin_s: float = 0.0
    dynamic_replan: bool = False


POLICIES: list[PolicySpec] = [
    PolicySpec("P1_count_first", "P1: Count First (Earliest-Finish)", "earliest_finish", margin_s=0.0, dynamic_replan=False),
    PolicySpec("P2_value_first", "P2: Value First (Greedy)", "greedy_value", margin_s=0.0, dynamic_replan=False),
    PolicySpec("P3_best_value", "P3: Best Value (Weighted DP Static)", "weighted_dp", margin_s=0.0, dynamic_replan=False),
    PolicySpec("P4a_margin_15s", "P4a: Best Value + 15s Margin", "weighted_dp", margin_s=SAFETY_MARGIN_1_S, dynamic_replan=False),
    PolicySpec("P4b_margin_30s", "P4b: Best Value + 30s Margin", "weighted_dp", margin_s=SAFETY_MARGIN_2_S, dynamic_replan=False),
    PolicySpec("P5_best_value_replan", "P5: Best Value + Dynamic Replan", "weighted_dp", margin_s=0.0, dynamic_replan=True),
]


def _build_candidate_dicts(
    twin: GroundNetworkTwin,
    margin_s: float,
    min_start_s: float,
    known_offline_stations: set[str],
) -> list[dict[str, Any]]:
    """Build scheduler candidate dicts from current twin state and safety margin."""
    candidates: list[dict[str, Any]] = []
    for w in twin.windows:
        if w.station in known_offline_stations:
            continue
        req_start = w.start_s + margin_s
        req_end = w.end_s - margin_s
        if req_end <= req_start + 1e-9:
            continue
        if req_start < min_start_s - 1e-9:
            continue

        sat = twin.satellites[w.satellite]
        st = twin.stations[w.station]
        usable_plan_s = max(0.0, (req_end - req_start) - st.setup_time_s)
        raw_mb = (usable_plan_s * sat.downlink_rate_mbps) / 8.0
        delivered_mb = round(min(raw_mb, sat.max_pass_backlog_mb), 4)
        value = round(delivered_mb * sat.priority_weight, 4)
        if value <= 0.0:
            continue

        candidates.append({
            "window_id": w.window_id,
            "satellite": w.satellite,
            "station": w.station,
            "start_s": req_start,
            "end_s": req_end,
            "win_start_s": w.start_s,
            "win_end_s": w.end_s,
            "duration_min": round((req_end - req_start) / 60.0, 2),
            "max_el_deg": w.max_el_deg,
            "assumed_data_mb": delivered_mb,
            "value": value,
        })
    return candidates


def select_plan_for_twin(
    twin: GroundNetworkTwin,
    spec: PolicySpec,
    known_offline_stations: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Select non-overlapping windows per station using Session 28 scheduling algorithms."""
    offline_set = known_offline_stations or set()
    lead_req = float(twin.config["default_lead_time_s"])
    min_start_s = twin.clock.now_s + lead_req

    candidates = _build_candidate_dicts(
        twin=twin,
        margin_s=spec.margin_s,
        min_start_s=min_start_s,
        known_offline_stations=offline_set,
    )

    fn_map = {
        "earliest_finish": earliest_finish_first,
        "greedy_value": greedy_by_value,
        "weighted_dp": weighted_interval_dp,
    }
    selector = fn_map[spec.method]

    by_station: dict[str, list[dict[str, Any]]] = {}
    for c in candidates:
        by_station.setdefault(c["station"], []).append(c)

    chosen_all: list[dict[str, Any]] = []
    for st_name in sorted(by_station):
        st_obj = twin.stations[st_name]
        turnaround_s = st_obj.setup_time_s + st_obj.teardown_time_s
        chosen_all.extend(selector(by_station[st_name], setup_teardown_s=turnaround_s))

    chosen_all.sort(key=lambda w: (float(w["start_s"]), str(w["station"]), str(w["satellite"])))
    return chosen_all


def apply_plan_to_twin(
    twin: GroundNetworkTwin,
    spec: PolicySpec,
    known_offline_stations: set[str] | None = None,
) -> None:
    """Cancel future RESERVED bookings if replanning, then submit the new plan to the twin."""
    if twin.clock.now_s > 0.0:
        for res in list(twin.reservations.values()):
            if res.state == "RESERVED":
                twin.cancel_reservation(res.reservation_id)

    plan = select_plan_for_twin(twin, spec, known_offline_stations=known_offline_stations)
    for item in plan:
        twin.request_reservation(
            satellite=item["satellite"],
            station=item["station"],
            start_s=float(item["start_s"]),
            end_s=float(item["end_s"]),
            window_id=item["window_id"],
            win_start_s=float(item["win_start_s"]),
            win_end_s=float(item["win_end_s"]),
        )
