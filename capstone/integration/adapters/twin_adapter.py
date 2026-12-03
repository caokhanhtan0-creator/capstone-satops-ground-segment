#!/usr/bin/env python3
"""Thin adapter connecting schedule_simulated.json to ground-network-twin/twin.py."""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
TWIN_DIR = REPO_ROOT / "ground-network-twin"
if str(TWIN_DIR) not in sys.path:
    sys.path.insert(0, str(TWIN_DIR))

from twin import GroundNetworkTwin  # noqa: E402

CAPSTONE_NET_RATE_MBPS = (38.4 * 0.80) / 1000.0
PASS_CSV_FIELDS = [
    "pass_id",
    "window_id",
    "satellite",
    "station",
    "start_utc",
    "end_utc",
    "state",
    "usable_time_s",
    "failure_reason",
]


def run_twin_adapter(
    windows_csv: Path,
    schedule_json: Path,
    out_passes_csv: Path,
    out_event_log_json: Path,
    *,
    epoch_utc: str = "2026-11-27T00:00:00Z",
    horizon_s: float = 86400.0,
    prediction_error_s: float = 0.0,
    outages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not windows_csv.is_file():
        raise FileNotFoundError(f"Missing windows CSV: {windows_csv}")
    if not schedule_json.is_file():
        raise FileNotFoundError(f"Missing schedule JSON: {schedule_json}")

    sched = json.loads(schedule_json.read_text(encoding="utf-8"))
    scheduled_windows = sched.get("scheduled_windows", [])
    if not scheduled_windows:
        raise ValueError("Schedule contains zero scheduled_windows")

    twin_cfg = {
        "epoch_utc": epoch_utc,
        "horizon_s": float(horizon_s),
        "default_downlink_rate_mbps": CAPSTONE_NET_RATE_MBPS,
        "default_lead_time_s": 0.0,
        "default_max_pass_backlog_mb": 128.0,
        "initial_queue_mb": 48.5,
        "periodic_batch_mb": 0.0,
    }
    twin = GroundNetworkTwin.from_windows_csv(str(windows_csv), config=twin_cfg)
    twin.set_prediction_error(float(prediction_error_s))

    for out in outages or []:
        twin.inject_station_outage(
            station=str(out["station"]),
            start_s=float(out["start_s"]),
            end_s=float(out["end_s"]),
        )

    res_to_win: dict[str, dict[str, Any]] = {}
    for w in scheduled_windows:
        res = twin.request_reservation(
            satellite=str(w["satellite"]),
            station=str(w["station"]),
            start_s=float(w["start_s"]),
            end_s=float(w["end_s"]),
            window_id=str(w["window_id"]),
            win_start_s=float(w.get("win_start_s", w["start_s"])),
            win_end_s=float(w.get("win_end_s", w["end_s"])),
        )
        if res.state != "RESERVED":
            raise RuntimeError(f"Twin rejected scheduled pass {w['window_id']}: {res.rejection_reason}")
        res_to_win[res.reservation_id] = w

    sim_end_s = max(float(horizon_s), max((float(w["end_s"]) for w in scheduled_windows), default=float(horizon_s)))
    twin.advance_to(sim_end_s)

    fail_reasons: dict[str, str] = {}
    for ev in twin.event_log:
        if ev.event_type == "RESERVATION_FAILED" and ev.reservation_id:
            fail_reasons[ev.reservation_id] = ev.detail

    pass_rows: list[dict[str, Any]] = []
    completed_count = 0
    failed_count = 0
    for idx, res in enumerate(
        sorted(twin.reservations.values(), key=lambda r: (r.start_s, r.station, r.reservation_id)),
        start=1,
    ):
        w = res_to_win[res.reservation_id]
        if res.state == "COMPLETED":
            completed_count += 1
        elif res.state == "FAILED":
            failed_count += 1
        pass_rows.append({
            "pass_id": f"PASS-{idx:03d}",
            "window_id": res.window_id or "",
            "satellite": res.satellite,
            "station": res.station,
            "start_utc": w["start_utc"],
            "end_utc": w["end_utc"],
            "state": res.state,
            "usable_time_s": f"{res.usable_time_s:.2f}",
            "failure_reason": fail_reasons.get(res.reservation_id, ""),
        })

    if completed_count + failed_count != len(scheduled_windows):
        raise RuntimeError(
            f"Twin accounting mismatch: completed ({completed_count}) + failed ({failed_count}) != scheduled ({len(scheduled_windows)})"
        )

    out_passes_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_passes_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=PASS_CSV_FIELDS)
        writer.writeheader()
        writer.writerows(pass_rows)

    event_dicts = [asdict(ev) for ev in twin.event_log]
    out_event_log_json.parent.mkdir(parents=True, exist_ok=True)
    out_event_log_json.write_text(json.dumps(event_dicts, indent=2) + "\n", encoding="utf-8")

    usable_min = round(sum(float(r["usable_time_s"]) for r in pass_rows) / 60.0, 2)
    lost_min = round(
        sum(
            (float(res_to_win[r.reservation_id]["end_s"]) - float(res_to_win[r.reservation_id]["start_s"]) - r.usable_time_s) / 60.0
            for r in twin.reservations.values()
        ),
        2,
    )
    return {
        "scheduled_count": len(scheduled_windows),
        "completed_count": completed_count,
        "failed_count": failed_count,
        "usable_contact_minutes": usable_min,
        "lost_contact_minutes": lost_min,
        "event_log_count": len(event_dicts),
    }
