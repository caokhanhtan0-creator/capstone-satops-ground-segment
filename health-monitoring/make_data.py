import os
import argparse
import numpy as np
import pandas as pd

# Lấy thư mục gốc chứa script hiện tại để đảm bảo tính độc lập về đường dẫn
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def generate_base_simulation(seed=25, start_time="2026-10-09 00:00:00"):
    # Set random seed dynamically
    np.random.seed(seed)
    
    num_samples = 24 * 60  # 1440 samples (24 hours at 1-minute intervals)
    timestamps = pd.date_range(start=start_time, periods=num_samples, freq="1min")
    
    # Orbit model parameters: 95-minute period, 35-minute eclipse duration
    orbit_period = 95
    eclipse_duration = 35
    minutes_in_orbit = np.arange(num_samples) % orbit_period
    eclipse_predicted = (minutes_in_orbit < eclipse_duration).astype(int)
    
    # Baseline telemetry models before noise
    batt_v_base = np.where(eclipse_predicted == 1, 
                           7.6 + 0.3 * (1 - minutes_in_orbit / eclipse_duration), 
                           7.9 + 0.2 * np.sin(np.pi * (minutes_in_orbit - eclipse_duration) / (orbit_period - eclipse_duration)))
    
    solar_current_base = np.where(eclipse_predicted == 1, 
                                  0.0, 
                                  0.9 * np.sin(np.pi * (minutes_in_orbit - eclipse_duration) / (orbit_period - eclipse_duration)))
    
    temp_panel_base = np.where(eclipse_predicted == 1, 
                               -20.0 + 10.0 * (1 - minutes_in_orbit / eclipse_duration), 
                               10.0 + 35.0 * np.sin(np.pi * (minutes_in_orbit - eclipse_duration) / (orbit_period - eclipse_duration)))
    
    temp_battery_base = np.where(eclipse_predicted == 1, 
                                 8.0 + 4.0 * (1 - minutes_in_orbit / eclipse_duration), 
                                 12.0 + 6.0 * np.sin(np.pi * (minutes_in_orbit - eclipse_duration - 5) / (orbit_period - eclipse_duration)))
    
    bus_current_base = np.full(num_samples, 0.35)
    
    # Counters & Flags
    uptime_s = np.arange(num_samples) * 60
    reset_count = np.zeros(num_samples, dtype=int)
    mode = np.full(num_samples, "NOMINAL", dtype=object)
    
    # Add small Gaussian noise to analog channels
    df = pd.DataFrame({
        'timestamp': timestamps,
        'eclipse_predicted': eclipse_predicted,
        'batt_v': batt_v_base + np.random.normal(0, 0.02, num_samples),
        'solar_current_a': np.maximum(0, solar_current_base + np.random.normal(0, 0.015, num_samples)),
        'temp_panel_c': temp_panel_base + np.random.normal(0, 0.5, num_samples),
        'temp_battery_c': temp_battery_base + np.random.normal(0, 0.2, num_samples),
        'bus_current_a': bus_current_base + np.random.normal(0, 0.01, num_samples),
        'uptime_s': uptime_s,
        'reset_count': reset_count,
        'mode': mode
    })
    return df

def main():
    parser = argparse.ArgumentParser(description="Generate synthetic satellite telemetry datasets.")
    parser.add_argument("--seed", type=int, default=25, help="Random seed for noise generation.")
    parser.add_argument("--start", type=str, default="2026-10-09 00:00:00", help="Start timestamp for simulation.")
    parser.add_argument("--shift", type=int, default=0, help="Minute shift for injected event positions.")
    parser.add_argument("--out-dir", type=str, default=os.path.join(BASE_DIR), help="Output directory for CSV files.")
    
    args = parser.parse_args()
    
    os.makedirs(args.out_dir, exist_ok=True)
    
    # Generate nominal dataset
    df_normal = generate_base_simulation(seed=args.seed, start_time=args.start)
    df_normal.to_csv(os.path.join(args.out_dir, "normal.csv"), index=False)
    
    # Generate anomalous dataset with exactly 6 injected events (with optional shift)
    df_anomalous = df_normal.copy()
    
    shift = args.shift
    
    # Event indices bound checks to prevent out-of-range index errors
    def safe_idx(idx):
        return max(0, min(idx + shift, len(df_normal) - 1))

    # Event 1: Spike (Glitch)
    idx1 = safe_idx(120)
    df_anomalous.loc[idx1, 'bus_current_a'] += 1.2

    # Event 2: Step Change
    idx2_start, idx2_end = safe_idx(300), safe_idx(450)
    df_anomalous.loc[idx2_start:idx2_end, 'bus_current_a'] += 0.15

    # Event 3: Slow Drift
    idx3_start, idx3_end = safe_idx(600), safe_idx(899)
    drift_len = idx3_end - idx3_start + 1
    drift_ramp = np.linspace(0, -0.25, drift_len)
    df_anomalous.loc[idx3_start:idx3_end, 'batt_v'] += drift_ramp

    # Event 4: Flatline (Stuck Sensor)
    idx4_start, idx4_end = safe_idx(950), safe_idx(1100)
    df_anomalous.loc[idx4_start:idx4_end, 'temp_battery_c'] = 14.2

    # Event 5: Reset Event (System Anomaly)
    idx5 = safe_idx(1150)
    df_anomalous.loc[idx5:, 'uptime_s'] = np.arange(len(df_anomalous) - idx5) * 60
    df_anomalous.loc[idx5:, 'reset_count'] += 1
    idx5_end = safe_idx(1180)
    df_anomalous.loc[idx5:idx5_end, 'mode'] = "SAFE"

    # Event 6: Not an Anomaly (Scheduled Maintenance / Commanded Mode)
    idx6_start, idx6_end = safe_idx(1300), safe_idx(1330)
    df_anomalous.loc[idx6_start:idx6_end, 'mode'] = "COMMANDED_PASS"

    df_anomalous.to_csv(os.path.join(args.out_dir, "anomalous.csv"), index=False)

    answer_key = pd.DataFrame([
        {"event_id": 1, "type": "spike", "start_time": str(df_normal.loc[idx1, 'timestamp']), "end_time": str(df_normal.loc[idx1, 'timestamp']), "channel": "bus_current_a", "is_real_anomaly": True},
        {"event_id": 2, "type": "step_change", "start_time": str(df_normal.loc[idx2_start, 'timestamp']), "end_time": str(df_normal.loc[idx2_end, 'timestamp']), "channel": "bus_current_a", "is_real_anomaly": True},
        {"event_id": 3, "type": "slow_drift", "start_time": str(df_normal.loc[idx3_start, 'timestamp']), "end_time": str(df_normal.loc[idx3_end, 'timestamp']), "channel": "batt_v", "is_real_anomaly": True},
        {"event_id": 4, "type": "flatline", "start_time": str(df_normal.loc[idx4_start, 'timestamp']), "end_time": str(df_normal.loc[idx4_end, 'timestamp']), "channel": "temp_battery_c", "is_real_anomaly": True},
        {"event_id": 5, "type": "reset", "start_time": str(df_normal.loc[idx5, 'timestamp']), "end_time": str(df_normal.loc[idx5_end, 'timestamp']), "channel": "uptime_s, reset_count, mode", "is_real_anomaly": True},
        {"event_id": 6, "type": "commanded_change", "start_time": str(df_normal.loc[idx6_start, 'timestamp']), "end_time": str(df_normal.loc[idx6_end, 'timestamp']), "channel": "mode", "is_real_anomaly": False}
    ])
    answer_key.to_csv(os.path.join(args.out_dir, "answer_key.csv"), index=False)

    print(f"Generated files successfully with seed={args.seed}, shift={args.shift} in directory: {args.out_dir}")

if __name__ == "__main__":
    main()