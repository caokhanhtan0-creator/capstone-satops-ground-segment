#!/usr/bin/env python3
"""Thin adapter connecting windows_capstone_simulated.csv to fleet-scheduling/scheduler.py."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
FLEET_DIR = REPO_ROOT / "fleet-scheduling"
if str(FLEET_DIR) not in sys.path:
    sys.path.insert(0, str(FLEET_DIR))

import scheduler  # noqa: E402

CAPSTONE_NET_RATE_MBPS = (38.4 * 0.80) / 1000.0  # 0.03072 Mbps decimal (38.4 kbps * 0.80)
MIN_USEFUL_DURATION_S = 60.0


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_scheduler_adapter(
    windows_csv: Path,
    out_schedule_json: Path,
    *,
    epoch_utc: str = "2026-11-27T00:00:00Z",
    tle_stale: bool = False,
    strategy: str = "weighted_dp",
    min_duration_s: float = MIN_USEFUL_DURATION_S,
) -> dict[str, Any]:
    if not windows_csv.is_file():
        raise FileNotFoundError(f"Missing windows CSV: {windows_csv}")

    cfg = dict(scheduler.CONFIG)
    cfg["default_downlink_rate_mbps"] = CAPSTONE_NET_RATE_MBPS
    cfg["default_max_pass_backlog_mb"] = 128.0

    raw_windows = scheduler.load_windows_csv(str(windows_csv), cfg=cfg)
    if not raw_windows:
        raise ValueError(f"No candidate windows found in {windows_csv}")

    epoch_dt = _parse_utc(epoch_utc)
    margin_s = 15.0 if tle_stale else 0.0
    policy_name = "P4a_margin_15s" if tle_stale else "P3_best_value"

    filtered: list[dict[str, Any]] = []
    for w in raw_windows:
        if float(w["max_el_deg"]) < 10.0:
            continue
        raw_s_dt = _parse_utc(str(w["start_utc"]))
        raw_e_dt = _parse_utc(str(w["end_utc"]))
        raw_start_s = (raw_s_dt - epoch_dt).total_seconds()
        raw_end_s = (raw_e_dt - epoch_dt).total_seconds()
        raw_dur_s = raw_end_s - raw_start_s
        if raw_dur_s < min_duration_s:
            continue
        adj_start_s = raw_start_s + margin_s
        adj_end_s = raw_end_s - margin_s
        adj_dur_s = adj_end_s - adj_start_s
        if adj_dur_s <= 0.0:
            continue

        s_dt = raw_s_dt + timedelta(seconds=margin_s)
        e_dt = raw_e_dt - timedelta(seconds=margin_s)
        data_mb, val = scheduler.compute_window_value(str(w["satellite"]), adj_dur_s, cfg=cfg)

        w_copy = dict(w)
        w_copy["win_start_utc"] = w["start_utc"]
        w_copy["win_end_utc"] = w["end_utc"]
        w_copy["win_start_s"] = raw_start_s
        w_copy["win_end_s"] = raw_end_s
        w_copy["start_utc"] = _fmt_utc(s_dt)
        w_copy["end_utc"] = _fmt_utc(e_dt)
        w_copy["start_s"] = adj_start_s
        w_copy["end_s"] = adj_end_s
        w_copy["duration_min"] = round(adj_dur_s / 60.0, 4)
        w_copy["assumed_data_mb"] = data_mb
        w_copy["value"] = val
        filtered.append(w_copy)

    if not filtered:
        raise ValueError("All windows filtered out by elevation/duration/margin rules")

    sched_res = scheduler.schedule_fleet(filtered, strategy=strategy, setup_teardown_s=0.0)

    out_payload = {
        "data_type": "simulated",
        "policy": policy_name,
        "strategy": strategy,
        "tle_stale": bool(tle_stale),
        "safety_margin_s": margin_s,
        "total_candidate_windows": sched_res["total_candidate_windows"],
        "served_count": sched_res["served_count"],
        "dropped_count": sched_res["dropped_count"],
        "total_contact_minutes": round(
            sum((float(w["end_s"]) - float(w["start_s"])) / 60.0 for w in sched_res["scheduled_windows"]), 2
        ),
        "per_station": sched_res["per_station"],
        "scheduled_windows": sched_res["scheduled_windows"],
    }
    out_schedule_json.parent.mkdir(parents=True, exist_ok=True)
    out_schedule_json.write_text(json.dumps(out_payload, indent=2) + "\n", encoding="utf-8")
    return out_payload
