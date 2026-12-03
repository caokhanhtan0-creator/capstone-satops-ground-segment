#!/usr/bin/env python3
"""Part D: Ground network scaling (1 -> 2 -> 3 stations) and simulated station outage experiment."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from predict_windows import WINDOW_END_UTC, WINDOW_START_UTC, parse_tle_file, DEFAULT_TLE_PATH
from scheduler import DEFAULT_CSV_PATH, load_windows_csv, schedule_fleet

FLEET_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PART_D_OUT = os.path.join(FLEET_DIR, "part_d_results.json")


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def longest_gap_per_satellite(
    scheduled_windows: list[dict[str, Any]],
    sat_names: list[str],
    start_utc: str = WINDOW_START_UTC,
    end_utc: str = WINDOW_END_UTC,
) -> dict[str, float]:
    """Compute longest gap (in minutes) between scheduled contacts for each satellite over the 24h horizon."""
    dt_start = _parse_utc(start_utc)
    dt_end = _parse_utc(end_utc)
    horizon_min = round((dt_end - dt_start).total_seconds() / 60.0, 2)

    out: dict[str, float] = {}
    for sat in sat_names:
        sat_wins = [w for w in scheduled_windows if w["satellite"] == sat]
        if not sat_wins:
            out[sat] = horizon_min
            continue
        intervals = sorted((_parse_utc(w["start_utc"]), _parse_utc(w["end_utc"])) for w in sat_wins)
        merged: list[tuple[datetime, datetime]] = []
        for s_dt, e_dt in intervals:
            if not merged or s_dt > merged[-1][1]:
                merged.append((s_dt, e_dt))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e_dt))

        gaps = [max(0.0, (merged[0][0] - dt_start).total_seconds() / 60.0)]
        for i in range(len(merged) - 1):
            gaps.append(max(0.0, (merged[i + 1][0] - merged[i][1]).total_seconds() / 60.0))
        gaps.append(max(0.0, (dt_end - merged[-1][1]).total_seconds() / 60.0))
        out[sat] = round(max(gaps), 2)
    return out


def evaluate_subset(
    all_windows: list[dict[str, Any]],
    active_stations: list[str],
    sat_names: list[str],
    strategy: str = "weighted_dp",
) -> dict[str, Any]:
    active_set = set(active_stations)
    sub_wins = [w for w in all_windows if w["station"] in active_set]
    res = schedule_fleet(sub_wins, strategy=strategy)

    horizon_min = (_parse_utc(WINDOW_END_UTC) - _parse_utc(WINDOW_START_UTC)).total_seconds() / 60.0
    util_by_station: dict[str, float] = {}
    for st in active_stations:
        st_mins = res["per_station"].get(st, {}).get("contact_minutes", 0.0)
        util_by_station[st] = round((st_mins / horizon_min) * 100.0, 2)

    busiest_st = max(util_by_station, key=lambda k: util_by_station[k]) if util_by_station else None
    busiest_util = util_by_station[busiest_st] if busiest_st else 0.0

    return {
        "stations": list(active_stations),
        "station_count": len(active_stations),
        "strategy": strategy,
        "candidate_windows_in_subset": len(sub_wins),
        "served_windows": res["served_count"],
        "dropped_windows": res["dropped_count"],
        "total_contact_minutes_used": res["total_contact_minutes"],
        "total_assumed_data_mb": res["total_assumed_data_mb"],
        "total_value": res["total_value"],
        "longest_gap_minutes_per_satellite": longest_gap_per_satellite(res["scheduled_windows"], sat_names),
        "station_utilisation_pct": util_by_station,
        "busiest_station": busiest_st,
        "busiest_station_utilisation_pct": busiest_util,
    }


def main() -> None:
    sats = parse_tle_file(DEFAULT_TLE_PATH)
    sat_names = [s[1] for s in sats]
    all_windows = load_windows_csv(DEFAULT_CSV_PATH)

    scenarios = {
        "1_station_hanoi": evaluate_subset(all_windows, ["Hanoi"], sat_names),
        "2_stations_hanoi_nairobi": evaluate_subset(all_windows, ["Hanoi", "Nairobi"], sat_names),
        "3_stations_all": evaluate_subset(all_windows, ["Hanoi", "Nairobi", "Svalbard"], sat_names),
        "outage_svalbard_lost_replan": evaluate_subset(all_windows, ["Hanoi", "Nairobi"], sat_names),
        "outage_hanoi_lost_replan": evaluate_subset(all_windows, ["Nairobi", "Svalbard"], sat_names),
    }

    out = {
        "strategy": "weighted_dp",
        "horizon_minutes": 1440.0,
        "scenarios": scenarios,
    }
    with open(DEFAULT_PART_D_OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
