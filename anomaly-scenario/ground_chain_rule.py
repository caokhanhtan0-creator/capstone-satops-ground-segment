#!/usr/bin/env python3
"""
Session 21 Feasibility Check: Ground-Chain / RF Link Anomaly Detection Rule

Evaluates a persistence-based RF link rule (rx_snr_db < 6.0 dB AND
frames_crc_fail > 0 for 10 consecutive 1-minute samples) against:
  1. The committed Stage 1 dataset (anomaly-scenario/stages/stage1.csv), which
     contains a planted 3-minute benign RF burst at minutes 80-82 (01:20-01:22).
  2. N freshly generated scenarios from make_scenario.py (unseeded; uses Python's
     secrets module, so family counts and onset minutes vary between runs).

Latency definition:
  (first_flag_timestamp - onset_timestamp) in minutes, where first_flag_timestamp
  is the timestamp of the 10th consecutive sample completing the rolling window
  (minimum possible latency is 9 minutes for a continuous fault starting at onset).

Disclosure:
  Thresholds (6.0 dB SNR limit, 10-minute persistence window) were selected with
  prior knowledge of make_scenario.py constants (~15 dB nominal SNR, ~3 dB fault
  SNR, and a 3-minute benign burst). This is a feasibility check, not proof that
  the rule generalizes to unseen flight telemetry.

Usage:
  python3.11 anomaly-scenario/ground_chain_rule.py [N]
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_scenario  # noqa: E402

SNR_THRESHOLD_DB = 6.0
PERSISTENCE_MIN = 10


def detect_ground_chain_faults(df, snr_thr=SNR_THRESHOLD_DB, win=PERSISTENCE_MIN):
    """Return timestamps where SNR < snr_thr and CRC failures > 0 for `win` consecutive rows."""
    cond = (df["rx_snr_db"] < snr_thr) & (df["frames_crc_fail"] > 0)
    triggered = cond.rolling(win, min_periods=win).sum() >= win
    return df.loc[triggered, "timestamp"]


def main():
    n_runs = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    stage1_csv = HERE / "stages" / "stage1.csv"

    print("==========================================================================")
    print("GROUND-CHAIN RULE FEASIBILITY CHECK")
    print(f"Rule: rx_snr_db < {SNR_THRESHOLD_DB} dB AND frames_crc_fail > 0 for {PERSISTENCE_MIN} consecutive min")
    print(f"Generator: make_scenario.py (unseeded / secrets module), runs = {n_runs}")
    print("Latency metric: (first_flag_timestamp - onset_timestamp) in minutes")
    print("==========================================================================")

    # 1. Check against committed Stage 1 telemetry (benign decoy at 01:20-01:22)
    s1_df = pd.read_csv(stage1_csv)
    s1_flags = detect_ground_chain_faults(s1_df)
    print(f"[Stage 1 Check] Benign burst (01:20-01:22) flags raised: {len(s1_flags)}")

    # 2. Evaluate across N fresh scenarios in isolated temporary directories
    gc_runs = 0
    gc_detected = 0
    latencies = []
    pre_onset_false_alarms = 0

    for _ in range(n_runs):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    make_scenario.generate_scenario()
            finally:
                os.chdir(cwd)

            key = json.loads((home / "satops-scenario-key" / "key.json").read_text(encoding="utf-8"))
            s1_gen = Path(tmp) / "anomaly-scenario" / "stages" / "stage1.csv"
            df_gen = pd.read_csv(s1_gen)

            onset_ts = pd.Timestamp(key["onset_timestamp"])
            flag_ts = pd.to_datetime(detect_ground_chain_faults(df_gen))

            pre_onset_false_alarms += int((flag_ts < onset_ts).sum())

            if key["fault_family"] == "ground_chain_fault":
                gc_runs += 1
                post_hits = flag_ts[flag_ts >= onset_ts]
                if len(post_hits) > 0:
                    gc_detected += 1
                    lat_min = int((post_hits.min() - onset_ts).total_seconds() // 60)
                    latencies.append(lat_min)

    lats_sorted = sorted(latencies)
    median_lat = lats_sorted[len(lats_sorted) // 2] if lats_sorted else "-"

    print(f"[Hold-out Check] Total fresh scenarios: {n_runs}")
    print(f"[Hold-out Check] ground_chain_fault detected: {gc_detected}/{gc_runs}")
    print(f"[Hold-out Check] Median detection latency: {median_lat} min (latencies: {lats_sorted})")
    print(f"[Hold-out Check] Pre-onset false alarms (all {n_runs} runs): {pre_onset_false_alarms}")
    print("==========================================================================")


if __name__ == "__main__":
    main()