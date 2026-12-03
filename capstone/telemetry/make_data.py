#!/usr/bin/env python3
"""Regenerate the simulated CSVs and their external answer keys from ONE recorded list of cases.

Why: dev seeds 104-107 were made with explicit --fault-family/--onset-step, which the old docs never
recorded, so `--seed 104` alone gives a different file. Every dataset must be reproducible from a command.

Usage (from the repository root):
  python capstone/telemetry/make_data.py --dev                      # sim_data/ normal_seed11 + dev_seed101..107
  python capstone/telemetry/make_data.py --balanced 301 312 --prefix holdout --out-dir /tmp/h --key-dir /tmp/hk
      # seeds 301..312, family cycles through all six families, onset random from the seed
Keys are written to --key-dir (default /tmp/capstone_telemetry_keys), never into the repository.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from capstone.telemetry.generate_simulated_telemetry import FAULT_FAMILIES, generate_run  # noqa: E402

FIELDS = [
    "timestamp_utc", "batt_v", "bus_current_a", "panel_temp_c", "bus_temp_c",
    "attitude_rate_dps", "mode", "reset_count", "uptime_s", "crc_ok", "rssi_dbm",
]

# (seed, fault_family or None = random from seed, onset_step or None = random from seed, normal_only)
DEV_CASES = [
    (11, None, None, True),
    (101, None, None, False),
    (102, None, None, False),
    (103, None, None, False),
    (104, "corrupted_frame_burst", 80, False),
    (105, "ground_link_crc_drop", 90, False),
    (106, "battery_voltage_sag", 100, False),
    (107, "benign_mode_change", 110, False),
]
DEV_FILE = {11: "normal_seed11.csv"}


def write_case(seed, family, onset, normal, out_csv: Path, key_dir: Path) -> dict:
    rows, key = generate_run(seed, fault_family=family, onset_step_index=onset, normal_only=normal)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    key_dir.mkdir(parents=True, exist_ok=True)
    (key_dir / f"key_seed_{seed}.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    return key


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help="write the standard dev set into --out-dir")
    ap.add_argument("--balanced", type=int, nargs=2, metavar=("FIRST", "LAST"),
                    help="seeds FIRST..LAST, family cycles through all six families")
    ap.add_argument("--prefix", default="holdout")
    ap.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent / "sim_data")
    ap.add_argument("--key-dir", type=Path, default=Path("/tmp/capstone_telemetry_keys"))
    a = ap.parse_args()
    if a.dev:
        for seed, fam, onset, normal in DEV_CASES:
            name = DEV_FILE.get(seed, f"dev_seed{seed}.csv")
            write_case(seed, fam, onset, normal, a.out_dir / name, a.key_dir)
            print("wrote", a.out_dir / name)
    if a.balanced:
        first, last = a.balanced
        for seed in range(first, last + 1):
            fam = FAULT_FAMILIES[(seed - first) % len(FAULT_FAMILIES)]
            write_case(seed, fam, None, False, a.out_dir / f"{a.prefix}_seed{seed}.csv", a.key_dir)
            print("wrote", a.out_dir / f"{a.prefix}_seed{seed}.csv", fam)


if __name__ == "__main__":
    main()
