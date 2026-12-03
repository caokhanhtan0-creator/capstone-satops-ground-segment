#!/usr/bin/env python3
"""Part C: Multi-satellite, multi-station contact window scheduler."""
from __future__ import annotations

import bisect
import csv
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

FLEET_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CSV_PATH = os.path.join(FLEET_DIR, "windows.csv")
DEFAULT_PART_C_OUT = os.path.join(FLEET_DIR, "part_c_results.json")

# SIMPLIFIED OPERATIONAL ASSUMPTIONS FOR EXERCISE VALUE MODEL (NOT REAL SPACECRAFT SPECS):
# Every rate, backlog, priority weight, and setup/teardown margin below is an explicit
# engineering assumption used to assign deterministic data values to predicted passes.
CONFIG: dict[str, Any] = {
    "assumptions_note": "All downlink rates, onboard backlogs, priority weights, and setup margins are simplified exercise assumptions.",
    "antennas_per_station": 1,       # ASSUMPTION: 1 steerable antenna per ground station
    "setup_teardown_s": 0.0,         # ASSUMPTION: 0 s retuning/slewing buffer (half-open [start, end) intervals)
    "downlink_rate_mbps": {          # ASSUMPTION: effective payload downlink rate per satellite (Mbps)
        "METEOR-M2 3": 1.20,
        "METEOR-M2 4": 1.20,
        "NOAA 19": 0.67,
        "NOAA 20 (JPSS-1)": 2.00,
        "ISS (ZARYA)": 0.50,
    },
    "default_downlink_rate_mbps": 1.00,  # ASSUMPTION: fallback rate for unlisted satellites (Mbps)
    "max_pass_backlog_mb": {             # ASSUMPTION: max onboard data available to dump in one pass (MB)
        "METEOR-M2 3": 120.0,
        "METEOR-M2 4": 120.0,
        "NOAA 19": 80.0,
        "NOAA 20 (JPSS-1)": 180.0,
        "ISS (ZARYA)": 40.0,
    },
    "default_max_pass_backlog_mb": 100.0,
    "priority_weight": {                 # ASSUMPTION: mission priority multiplier per satellite
        "METEOR-M2 3": 1.2,
        "METEOR-M2 4": 1.2,
        "NOAA 19": 1.0,
        "NOAA 20 (JPSS-1)": 1.1,
        "ISS (ZARYA)": 0.8,
    },
    "default_priority_weight": 1.0,
}


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def compute_window_value(sat_name: str, duration_s: float, cfg: dict[str, Any] = CONFIG) -> tuple[float, float]:
    """Return (expected_data_mb, weighted_value) from explicit CONFIG assumptions."""
    rate_mbps = float(cfg["downlink_rate_mbps"].get(sat_name, cfg["default_downlink_rate_mbps"]))
    backlog_mb = float(cfg["max_pass_backlog_mb"].get(sat_name, cfg["default_max_pass_backlog_mb"]))
    weight = float(cfg["priority_weight"].get(sat_name, cfg["default_priority_weight"]))

    raw_mb = (duration_s * rate_mbps) / 8.0
    delivered_mb = round(min(raw_mb, backlog_mb), 4)
    value = round(delivered_mb * weight, 4)
    return delivered_mb, value


def load_windows_csv(csv_path: str = DEFAULT_CSV_PATH, cfg: dict[str, Any] = CONFIG) -> list[dict[str, Any]]:
    """Load windows.csv (columns: satellite, station, start_utc, end_utc, max_el_deg) and attach assumed values."""
    rows: list[dict[str, Any]] = []
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        raw_rows = list(reader)

    if not raw_rows:
        return []

    parsed_times = [(_parse_utc(r["start_utc"]), _parse_utc(r["end_utc"])) for r in raw_rows]
    epoch_ref = min(s for s, _ in parsed_times)

    for idx, (r, (s_dt, e_dt)) in enumerate(zip(raw_rows, parsed_times)):
        dur_s = max(0.0, (e_dt - s_dt).total_seconds())
        sat = r["satellite"].strip()
        st = r["station"].strip()
        data_mb, val = compute_window_value(sat, dur_s, cfg)
        rows.append({
            "window_id": f"W{idx + 1:03d}_{sat}_{st}",
            "satellite": sat,
            "station": st,
            "start_utc": r["start_utc"].strip(),
            "end_utc": r["end_utc"].strip(),
            "start_s": (s_dt - epoch_ref).total_seconds(),
            "end_s": (e_dt - epoch_ref).total_seconds(),
            "duration_min": round(dur_s / 60.0, 2),
            "max_el_deg": float(r["max_el_deg"]),
            "assumed_data_mb": data_mb,
            "value": val,
        })
    return rows


def _non_overlapping(candidate: dict[str, Any], chosen: list[dict[str, Any]], setup_teardown_s: float) -> bool:
    """Half-open interval [start_s, end_s + setup_teardown_s) conflict check."""
    cs = float(candidate["start_s"])
    ce = float(candidate["end_s"]) + setup_teardown_s
    for w in chosen:
        ws = float(w["start_s"])
        we = float(w["end_s"]) + setup_teardown_s
        if not (ce <= ws or cs >= we):
            return False
    return True


def earliest_finish_first(
    station_windows: list[dict[str, Any]],
    setup_teardown_s: float | None = None,
) -> list[dict[str, Any]]:
    """Strategy 1 (1 antenna): Sort by end_s ascending; maximizes pass count."""
    if not station_windows:
        return []
    buf = float(CONFIG["setup_teardown_s"] if setup_teardown_s is None else setup_teardown_s)
    ordered = sorted(station_windows, key=lambda w: (float(w["end_s"]), float(w["start_s"]), str(w.get("window_id", ""))))
    chosen: list[dict[str, Any]] = []
    last_end = float("-inf")
    for w in ordered:
        if float(w["start_s"]) >= last_end:
            chosen.append(w)
            last_end = float(w["end_s"]) + buf
    return chosen


def greedy_by_value(
    station_windows: list[dict[str, Any]],
    setup_teardown_s: float | None = None,
) -> list[dict[str, Any]]:
    """Strategy 2 (1 antenna): Pick highest value first if non-overlapping."""
    if not station_windows:
        return []
    buf = float(CONFIG["setup_teardown_s"] if setup_teardown_s is None else setup_teardown_s)
    ordered = sorted(
        station_windows,
        key=lambda w: (-float(w["value"]), float(w["end_s"]), float(w["start_s"]), str(w.get("window_id", ""))),
    )
    chosen: list[dict[str, Any]] = []
    for w in ordered:
        if _non_overlapping(w, chosen, buf):
            chosen.append(w)
    return sorted(chosen, key=lambda w: (float(w["start_s"]), float(w["end_s"])))


def weighted_interval_dp(
    station_windows: list[dict[str, Any]],
    setup_teardown_s: float | None = None,
) -> list[dict[str, Any]]:
    """Strategy 3 (1 antenna): Exact dynamic programming for maximum total value."""
    if not station_windows:
        return []
    buf = float(CONFIG["setup_teardown_s"] if setup_teardown_s is None else setup_teardown_s)
    ordered = sorted(
        station_windows,
        key=lambda w: (float(w["end_s"]) + buf, float(w["start_s"]), -float(w["value"]), str(w.get("window_id", ""))),
    )
    n = len(ordered)
    eff_ends = [float(w["end_s"]) + buf for w in ordered]

    # p[i] = rightmost index < i whose effective end <= start_s[i]
    p = [-1] * n
    for i in range(n):
        idx = bisect.bisect_right(eff_ends, float(ordered[i]["start_s"]), 0, i) - 1
        p[i] = idx

    dp = [0.0] * (n + 1)
    take = [False] * n
    for i in range(n):
        val_i = float(ordered[i]["value"])
        inc_val = val_i + dp[p[i] + 1]
        exc_val = dp[i]
        if inc_val > exc_val + 1e-12:
            dp[i + 1] = inc_val
            take[i] = True
        else:
            dp[i + 1] = exc_val

    chosen: list[dict[str, Any]] = []
    i = n - 1
    while i >= 0:
        if take[i]:
            chosen.append(ordered[i])
            i = p[i]
        else:
            i -= 1
    chosen.reverse()
    return chosen


def max_overlap_depth(
    windows: list[dict[str, Any]],
    setup_teardown_s: float | None = None,
) -> dict[str, int]:
    """Strategy 4: Minimum antennas needed per station to serve 100% of windows (half-open intervals)."""
    if not windows:
        return {}
    buf = float(CONFIG["setup_teardown_s"] if setup_teardown_s is None else setup_teardown_s)
    by_station: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for w in windows:
        by_station[str(w["station"])].append(w)

    depths: dict[str, int] = {}
    for st, st_wins in sorted(by_station.items()):
        # Half-open [start, end): process end (-1) before start (+1) at identical timestamps
        events: list[tuple[float, int]] = []
        for w in st_wins:
            s = float(w["start_s"])
            e = float(w["end_s"]) + buf
            if e > s:
                events.append((s, 1))
                events.append((e, -1))
        events.sort(key=lambda ev: (ev[0], ev[1]))
        cur = 0
        best = 0
        for _, delta in events:
            cur += delta
            if cur > best:
                best = cur
        depths[st] = best
    return depths


def schedule_fleet(
    windows: list[dict[str, Any]],
    strategy: str = "weighted_dp",
    setup_teardown_s: float | None = None,
) -> dict[str, Any]:
    """Schedule windows independently per station (1 antenna per station) using the chosen strategy."""
    fn_map = {
        "earliest_finish": earliest_finish_first,
        "greedy_value": greedy_by_value,
        "weighted_dp": weighted_interval_dp,
    }
    if strategy not in fn_map:
        raise ValueError(f"Unknown strategy: {strategy}")

    by_station: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for w in windows:
        by_station[str(w["station"])].append(w)

    selected: list[dict[str, Any]] = []
    per_station: dict[str, dict[str, Any]] = {}
    for st in sorted(by_station):
        st_wins = by_station[st]
        chosen = fn_map[strategy](st_wins, setup_teardown_s=setup_teardown_s)
        selected.extend(chosen)
        per_station[st] = {
            "candidate_windows": len(st_wins),
            "served_windows": len(chosen),
            "dropped_windows": len(st_wins) - len(chosen),
            "contact_minutes": round(sum(float(w["duration_min"]) for w in chosen), 2),
            "total_value": round(sum(float(w["value"]) for w in chosen), 4),
        }

    selected.sort(key=lambda w: (float(w["start_s"]), str(w["station"]), str(w["satellite"])))
    return {
        "strategy": strategy,
        "total_candidate_windows": len(windows),
        "served_count": len(selected),
        "dropped_count": len(windows) - len(selected),
        "total_contact_minutes": round(sum(float(w["duration_min"]) for w in selected), 2),
        "total_assumed_data_mb": round(sum(float(w.get("assumed_data_mb", 0.0)) for w in selected), 2),
        "total_value": round(sum(float(w["value"]) for w in selected), 4),
        "per_station": per_station,
        "scheduled_windows": selected,
    }


def main() -> None:
    windows = load_windows_csv(DEFAULT_CSV_PATH)
    depths = max_overlap_depth(windows)
    comparisons = {}
    for strat in ("earliest_finish", "greedy_value", "weighted_dp"):
        res = schedule_fleet(windows, strategy=strat)
        comparisons[strat] = {k: v for k, v in res.items() if k != "scheduled_windows"}

    out = {
        "assumptions": CONFIG,
        "max_overlap_depth_per_station": depths,
        "strategies": comparisons,
    }
    with open(DEFAULT_PART_C_OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
