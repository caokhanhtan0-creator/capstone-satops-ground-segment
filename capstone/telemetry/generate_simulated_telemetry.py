#!/usr/bin/env python3
"""Simulated telemetry generator for Capstone Session 32 (500 km circular SSO).

SIMULATED DATA & SIMPLIFIED PHYSICS:
All generated telemetry rows are synthetic/simulated with simplified orbital/thermal/power
models for testing ground analysis and anomaly detection. Not real spacecraft telemetry.
Answer keys are written outside the repository under /tmp/capstone_telemetry_keys/ by default.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

FAULT_FAMILIES = [
    "ground_link_crc_drop",
    "benign_mode_change",
    "corrupted_frame_burst",
    "battery_voltage_sag",
    "slow_drift",
    "flatline_or_counter_stall",
]


def generate_run(
    seed: int,
    n_steps: int = 240,
    fault_family: str | None = None,
    onset_step_index: int | None = None,
    normal_only: bool = False,
) -> tuple[list[dict], dict]:
    rng = random.Random(seed)
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    period_min = 94.6163

    if normal_only:
        chosen_family = "none"
        onset_idx = None
    else:
        chosen_family = fault_family or rng.choice(FAULT_FAMILIES)
        if onset_step_index is not None:
            onset_idx = onset_step_index
        else:
            onset_idx = rng.randint(60, max(65, n_steps - 50))

    rows: list[dict] = []
    reset_count = 0
    base_uptime = 36000

    for i in range(n_steps):
        ts = t0 + timedelta(seconds=60 * i)
        ts_str = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        phase = (2.0 * math.pi * (i % max(1, int(round(period_min))))) / period_min

        batt_v = round(12.05 + 0.25 * math.sin(phase) + rng.gauss(0.0, 0.02), 3)
        bus_current_a = round(1.15 + 0.35 * max(0.0, math.sin(phase)) + rng.gauss(0.0, 0.03), 3)
        panel_temp_c = round(12.0 + 28.0 * math.sin(phase - 0.4) + rng.gauss(0.0, 0.6), 2)
        bus_temp_c = round(20.0 + 5.0 * math.sin(phase - 0.8) + rng.gauss(0.0, 0.25), 2)
        attitude_rate_dps = round(abs(0.18 + 0.12 * math.cos(phase)) + abs(rng.gauss(0.0, 0.02)), 4)
        mode = "NOMINAL"
        uptime_s = base_uptime + 60 * i
        crc_ok = 1
        rssi_dbm = round(-88.0 + 6.0 * math.cos(phase) + rng.gauss(0.0, 0.8), 2)

        if not normal_only and onset_idx is not None and i >= onset_idx:
            dt_steps = i - onset_idx
            if chosen_family == "ground_link_crc_drop":
                crc_ok = 0 if (dt_steps % 2 == 0) else 1
                rssi_dbm = round(-114.0 + rng.gauss(0.0, 1.0), 2)
            elif chosen_family == "benign_mode_change":
                if dt_steps < 12:
                    mode = "STANDBY"
                    bus_current_a = round(0.75 + rng.gauss(0.0, 0.02), 3)
                else:
                    mode = "NOMINAL"
            elif chosen_family == "corrupted_frame_burst":
                if dt_steps < 8:
                    crc_ok = 0
                    panel_temp_c = "NaN"
                    rssi_dbm = "NaN"
            elif chosen_family == "battery_voltage_sag":
                batt_v = round(max(10.20, 11.15 - 0.02 * dt_steps + rng.gauss(0.0, 0.02)), 3)
            elif chosen_family == "slow_drift":
                # r1: the drift is ADDED to the normal orbit curve. Before, it replaced the curve with a line
                # starting at 20.0 degC, so the apparent size of the onset depended on the orbit phase.
                bus_temp_c = round(bus_temp_c + 0.35 * dt_steps, 2)
            elif chosen_family == "flatline_or_counter_stall":
                panel_temp_c = 15.500
                uptime_s = base_uptime + 60 * onset_idx
                if dt_steps == 5:
                    reset_count += 1

        rows.append({
            "timestamp_utc": ts_str,
            "batt_v": batt_v,
            "bus_current_a": bus_current_a,
            "panel_temp_c": panel_temp_c,
            "bus_temp_c": bus_temp_c,
            "attitude_rate_dps": attitude_rate_dps,
            "mode": mode,
            "reset_count": reset_count,
            "uptime_s": uptime_s,
            "crc_ok": crc_ok,
            "rssi_dbm": rssi_dbm,
        })

    true_onset_utc = (t0 + timedelta(seconds=60 * onset_idx)).strftime("%Y-%m-%dT%H:%M:%SZ") if onset_idx is not None else None
    key = {
        "seed": seed,
        "normal_only": normal_only,
        "fault_family": chosen_family,
        "onset_step_index": onset_idx,
        "true_onset_utc": true_onset_utc,
        "data_provenance": "simulated_simplified_physics",
    }
    return rows, key


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate simulated CubeSat telemetry and external answer key.")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--steps", type=int, default=240)
    parser.add_argument("--fault-family", type=str, default=None, choices=FAULT_FAMILIES)
    parser.add_argument("--onset-step", type=int, default=None)
    parser.add_argument("--normal-only", action="store_true")
    parser.add_argument("--out-csv", type=Path, required=True)
    parser.add_argument("--key-dir", type=Path, default=Path("/tmp/capstone_telemetry_keys"))
    args = parser.parse_args()

    rows, key = generate_run(
        args.seed,
        n_steps=args.steps,
        fault_family=args.fault_family,
        onset_step_index=args.onset_step,
        normal_only=args.normal_only,
    )

    args.out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "timestamp_utc",
        "batt_v",
        "bus_current_a",
        "panel_temp_c",
        "bus_temp_c",
        "attitude_rate_dps",
        "mode",
        "reset_count",
        "uptime_s",
        "crc_ok",
        "rssi_dbm",
    ]
    with args.out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    args.key_dir.mkdir(parents=True, exist_ok=True)
    key_path = args.key_dir / f"key_seed_{args.seed}.json"
    key_path.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote simulated CSV: {args.out_csv} (external key: {key_path})")


if __name__ == "__main__":
    main()
