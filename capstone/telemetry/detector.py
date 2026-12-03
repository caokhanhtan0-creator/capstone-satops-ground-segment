#!/usr/bin/env python3
"""Telemetry anomaly detector for Capstone Session 32 (simulated data)."""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

GROUND_REASONS = {"corrupted_frame_burst", "ground_link_crc_drop", "out_of_range:rssi_dbm"}


def _parse_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_ts(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _load_orbit_baseline(th: dict, thresholds_path: Path | None) -> dict | None:
    name = th.get("orbit_baseline_file")
    if not name or thresholds_path is None:
        return None
    path = Path(thresholds_path).parent / name
    return json.loads(path.read_text(encoding="utf-8"))


def classify_domain(reasons: list[str]) -> str:
    if not reasons:
        return "none"
    has_ground = any(r in GROUND_REASONS for r in reasons)
    has_sc = any(r not in GROUND_REASONS for r in reasons)
    if has_ground and has_sc:
        return "mixed"
    return "ground_chain" if has_ground else "spacecraft"


def detect_telemetry(
    csv_path: Path,
    limits_path: Path,
    thresholds_path: Path | None = None,
    mode: str = "extended",
) -> list[dict]:
    limits = json.loads(limits_path.read_text(encoding="utf-8"))["channels"]
    th = json.loads(thresholds_path.read_text(encoding="utf-8")) if thresholds_path else {}

    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    flags: list[dict] = []

    persist_req = int(th.get("range_persistence_steps", 2))
    streak: dict[str, int] = {k: 0 for k in limits}

    crc_win = int(th.get("ground_crc_fail_window", 4))
    crc_min_bad = int(th.get("ground_crc_fail_min_bad", 2))
    corrupt_min_bad = int(th.get("corrupted_burst_min_bad", 3))
    drift_resid = float(th.get("drift_residual_degc", 1.0))
    drift_persist = int(th.get("drift_persist_steps", 3))
    baseline = _load_orbit_baseline(th, thresholds_path)
    drift_streak = 0
    flat_win = int(th.get("flatline_window", 6))
    stall_win = int(th.get("uptime_stall_window", 4))

    bad_crc_hist: list[int] = []
    corrupt_row_hist: list[int] = []
    panel_temp_hist: list[float] = []
    uptime_hist: list[float] = []
    prev_reset: int | None = None

    for idx, r in enumerate(rows):
        ts = r.get("timestamp_utc", "")
        row_reasons: list[str] = []
        rule_origins: dict[str, str] = {}

        # Plain range check (mode="basic" runs only this)
        for ch, cfg in limits.items():
            v = _parse_float(r.get(ch))
            if v is not None and (v < float(cfg["min"]) or v > float(cfg["max"])):
                streak[ch] += 1
                if streak[ch] >= persist_req:
                    reason = f"out_of_range:{ch}"
                    row_reasons.append(reason)
                    rule_origins[reason] = "range_check"
            else:
                streak[ch] = 0

        if mode == "extended":
            crc_val = _parse_float(r.get("crc_ok"))
            rssi_val = _parse_float(r.get("rssi_dbm"))
            panel_val = _parse_float(r.get("panel_temp_c"))
            bus_val = _parse_float(r.get("bus_temp_c"))
            up_val = _parse_float(r.get("uptime_s"))
            rst_val = _parse_float(r.get("reset_count"))
            op_mode = (r.get("mode") or "").strip().upper()

            if op_mode == "SAFE":
                row_reasons.append("safe_mode_entered")
                rule_origins["safe_mode_entered"] = "extended_rule"

            is_bad_crc = 1 if (crc_val is None or int(crc_val) == 0) else 0
            is_corrupt_row = 1 if (is_bad_crc == 1 and (panel_val is None or rssi_val is None)) else 0

            bad_crc_hist.append(is_bad_crc)
            if len(bad_crc_hist) > crc_win:
                bad_crc_hist.pop(0)

            corrupt_row_hist.append(is_corrupt_row)
            if len(corrupt_row_hist) > crc_win:
                corrupt_row_hist.pop(0)

            if sum(corrupt_row_hist) >= corrupt_min_bad:
                row_reasons.append("corrupted_frame_burst")
                rule_origins["corrupted_frame_burst"] = "extended_rule"
            elif sum(bad_crc_hist) >= crc_min_bad and (rssi_val is None or rssi_val < float(limits.get("rssi_dbm", {}).get("min", -105.0))):
                row_reasons.append("ground_link_crc_drop")
                rule_origins["ground_link_crc_drop"] = "extended_rule"

            # Drift = bus_temp_c above the NORMAL value for this orbit phase, several steps in a row.
            # (A "keeps rising" rule fires on every normal warm-up; see build_orbit_baseline.py.)
            if baseline is not None and bus_val is not None:
                t = _parse_ts(ts)
                if t is not None:
                    epoch = _parse_ts(baseline["epoch_utc"])
                    k = int((t - epoch).total_seconds() // baseline["step_s"]) % baseline["orbit_steps"]
                    resid = bus_val - baseline["mean_by_phase"][k]
                    drift_streak = drift_streak + 1 if resid >= drift_resid else 0
                    if drift_streak >= drift_persist:
                        row_reasons.append("slow_drift:bus_temp_c")
                        rule_origins["slow_drift:bus_temp_c"] = "extended_rule"

            if panel_val is not None:
                panel_temp_hist.append(panel_val)
                if len(panel_temp_hist) > flat_win:
                    panel_temp_hist.pop(0)
                if len(panel_temp_hist) == flat_win and len({round(x, 6) for x in panel_temp_hist}) == 1:
                    row_reasons.append("flatline:panel_temp_c")
                    rule_origins["flatline:panel_temp_c"] = "extended_rule"

            if up_val is not None:
                uptime_hist.append(up_val)
                if len(uptime_hist) > stall_win:
                    uptime_hist.pop(0)
                if len(uptime_hist) == stall_win and len({round(x, 6) for x in uptime_hist}) == 1:
                    row_reasons.append("counter_stall:uptime_s")
                    rule_origins["counter_stall:uptime_s"] = "extended_rule"

            if rst_val is not None:
                rst_int = int(rst_val)
                if prev_reset is not None and rst_int > prev_reset:
                    row_reasons.append("reset_count_increment")
                    rule_origins["reset_count_increment"] = "extended_rule"
                prev_reset = rst_int

        if row_reasons:
            flags.append({
                "row_index": idx,
                "timestamp_utc": ts,
                "reasons": row_reasons,
                "rule_origins": rule_origins,
                "domain": classify_domain(row_reasons),
            })

    return flags
