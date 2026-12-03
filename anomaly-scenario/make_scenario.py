import os
import random
import secrets
import json
import argparse
import pandas as pd
import numpy as np


def generate_scenario(seed=None, stages_dir=None, key_dir=None):
    """Generate a 720-minute scenario across 3 stages.

    seed=None uses cryptographic randomness (secrets) for blind scenarios;
    seed=<int> makes fault family, onset, severity, and noise reproducible.
    """
    if seed is None:
        choice = secrets.choice
        randbelow = secrets.randbelow
    else:
        rng = random.Random(seed)
        np.random.seed(seed)
        choice = rng.choice
        randbelow = rng.randrange

    repo_stages_dir = stages_dir or "anomaly-scenario/stages"
    os.makedirs(repo_stages_dir, exist_ok=True)

    external_key_dir = key_dir or os.path.expanduser("~/satops-scenario-key")
    os.makedirs(external_key_dir, exist_ok=True)

    fault_families = [
        "battery_degradation",
        "solar_attitude_fault",
        "stuck_on_load",
        "sensor_bias",
        "ground_chain_fault",
    ]
    chosen_fault = choice(fault_families)

    onset_minute = randbelow(180) + 120
    severity_factor = choice([1.2, 1.5, 2.0])

    total_minutes = 720
    start_time = pd.Timestamp("2026-10-09 00:00:00")
    timestamps = [start_time + pd.Timedelta(minutes=i) for i in range(total_minutes)]

    minutes = np.arange(total_minutes)
    orbit_phase = minutes % 95

    batt_v = 12.0 - 0.5 * np.sin(2 * np.pi * orbit_phase / 95) + np.random.normal(0, 0.02, total_minutes)
    solar_current_a = 2.5 * np.maximum(0, np.sin(2 * np.pi * orbit_phase / 95)) + np.random.normal(0, 0.05, total_minutes)
    temp_panel_c = 20.0 + 30.0 * np.sin(2 * np.pi * orbit_phase / 95) + np.random.normal(0, 0.5, total_minutes)
    temp_battery_c = 15.0 + 5.0 * np.sin(2 * np.pi * orbit_phase / 95) + np.random.normal(0, 0.2, total_minutes)
    bus_current_a = 1.2 + np.random.normal(0, 0.01, total_minutes)

    uptime_s = np.arange(total_minutes) * 60
    mode = ["NOMINAL"] * total_minutes
    eclipse_predicted = (np.sin(2 * np.pi * orbit_phase / 95) < 0).astype(int)

    attitude_rate_dps = np.random.normal(0.01, 0.002, total_minutes)
    rx_snr_db = 15.0 + np.random.normal(0, 1.0, total_minutes)
    frames_received = np.ones(total_minutes, dtype=int) * 60
    frames_crc_fail = np.zeros(total_minutes, dtype=int)

    decoy_minute = 400
    for i in range(decoy_minute, min(decoy_minute + 10, total_minutes)):
        mode[i] = "STANDBY"

    burst_minute = 80
    for i in range(burst_minute, min(burst_minute + 3, total_minutes)):
        frames_crc_fail[i] = 5
        rx_snr_db[i] = 5.0

    if chosen_fault == "battery_degradation":
        for i in range(onset_minute, total_minutes):
            batt_v[i] -= 0.001 * (i - onset_minute) * severity_factor
    elif chosen_fault == "solar_attitude_fault":
        for i in range(onset_minute, total_minutes):
            solar_current_a[i] *= max(0.2, 1.0 - 0.002 * (i - onset_minute))
            attitude_rate_dps[i] += 0.05 * severity_factor
    elif chosen_fault == "stuck_on_load":
        for i in range(onset_minute, total_minutes):
            bus_current_a[i] += 0.5
            temp_battery_c[i] += 0.01 * (i - onset_minute)
    elif chosen_fault == "sensor_bias":
        for i in range(onset_minute, total_minutes):
            temp_battery_c[i] += 5.0
    elif chosen_fault == "ground_chain_fault":
        for i in range(onset_minute, total_minutes):
            rx_snr_db[i] = 3.0 + np.random.normal(0, 0.5)
            frames_crc_fail[i] = int(randbelow(10))
            frames_received[i] = int(60 - frames_crc_fail[i])

    df_full = pd.DataFrame({
        "timestamp": timestamps,
        "batt_v": batt_v,
        "solar_current_a": solar_current_a,
        "temp_panel_c": temp_panel_c,
        "temp_battery_c": temp_battery_c,
        "bus_current_a": bus_current_a,
        "uptime_s": uptime_s,
        "mode": mode,
        "eclipse_predicted": eclipse_predicted,
        "attitude_rate_dps": attitude_rate_dps,
        "rx_snr_db": rx_snr_db,
        "frames_received": frames_received,
        "frames_crc_fail": frames_crc_fail,
    })

    stage1_df = df_full.iloc[0:360].copy()
    stage2_df = df_full.iloc[360:540].copy()
    stage3_df = df_full.iloc[540:720].copy()

    cmd_log_1 = pd.DataFrame({"timestamp": [timestamps[100]], "command": ["NO_OP"], "status": ["SUCCESS"]})
    cmd_log_2 = pd.DataFrame({"timestamp": [timestamps[decoy_minute]], "command": ["MODE_CHANGE_STANDBY"], "status": ["SUCCESS"]})
    cmd_log_3 = pd.DataFrame({"timestamp": [timestamps[560]], "command": ["CORRECTIVE_ACTION"], "status": ["SUCCESS"]})

    stage1_df.to_csv(os.path.join(repo_stages_dir, "stage1.csv"), index=False)
    cmd_log_1.to_csv(os.path.join(repo_stages_dir, "command_log_stage1.csv"), index=False)

    stage2_df.to_csv(os.path.join(external_key_dir, "stage2.csv"), index=False)
    cmd_log_2.to_csv(os.path.join(external_key_dir, "command_log_stage2.csv"), index=False)

    stage3_df.to_csv(os.path.join(external_key_dir, "stage3.csv"), index=False)
    cmd_log_3.to_csv(os.path.join(external_key_dir, "command_log_stage3.csv"), index=False)

    key_data = {
        "fault_family": chosen_fault,
        "onset_minute": int(onset_minute),
        "onset_timestamp": str(timestamps[onset_minute]),
    }
    with open(os.path.join(external_key_dir, "key.json"), "w") as f:
        json.dump(key_data, f, indent=4)

    print(f"stage1.csv: {len(stage1_df)} rows")
    print(f"command_log_stage1.csv: {len(cmd_log_1)} rows")
    print(f"stage2.csv: {len(stage2_df)} rows")
    print(f"command_log_stage2.csv: {len(cmd_log_2)} rows")
    print(f"stage3.csv: {len(stage3_df)} rows")
    print(f"command_log_stage3.csv: {len(cmd_log_3)} rows")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None, help="reproducible scenario (omit for blind mode)")
    ap.add_argument("--stages-dir", default=None)
    ap.add_argument("--key-dir", default=None)
    args = ap.parse_args()
    generate_scenario(args.seed, args.stages_dir, args.key_dir)
