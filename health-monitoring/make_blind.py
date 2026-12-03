import pandas as pd
import numpy as np
import random
import os
import argparse
import secrets
from datetime import datetime, timedelta

def generate_blind_dataset(seed=None, out_dir=None, key_path=None):
    # Seed is random unless given; it is saved next to the key (outside the repo), never printed.
    if seed is None:
        seed = secrets.randbelow(2**31)
    random.seed(seed)
    np.random.seed(seed)
    # 1. Base timeline: 24 hours (1440 samples at 1-min interval)
    start_time = datetime(2026, 10, 12, 0, 0, 0)
    timestamps = [start_time + timedelta(minutes=i) for i in range(1440)]
    df = pd.DataFrame({'timestamp': timestamps})

    # Nominal baseline generation
    t = np.arange(1440)
    orbital_period = 95  # minutes
    
    # 2-cell battery voltage (7.4V - 8.15V)
    df['batt_v'] = 7.80 + 0.30 * np.sin(2 * np.pi * t / orbital_period) + np.random.normal(0, 0.02, 1440)
    # Solar panel current (0A in eclipse, ~0.9A in sunlight)
    solar_raw = np.sin(2 * np.pi * t / orbital_period)
    df['solar_current_a'] = np.where(solar_raw > 0, 0.90 * solar_raw + np.random.normal(0, 0.01, 1440), 0.0)
    # Bus current (~0.35A baseline)
    df['bus_current_a'] = 0.35 + np.random.normal(0, 0.01, 1440)
    # Temperatures
    df['temp_panel_c'] = 12.0 + 33.0 * np.sin(2 * np.pi * t / orbital_period) + np.random.normal(0, 0.5, 1440)
    df['temp_battery_c'] = 13.0 + 5.0 * np.sin(2 * np.pi * t / orbital_period - 0.5) + np.random.normal(0, 0.2, 1440)
    # Discrete channels
    df['uptime_s'] = np.arange(1440) * 60
    df['reset_count'] = 0
    df['mode'] = 'NOMINAL'

    # 2. Random Anomaly Injections
    anomaly_types = ['spike', 'step_change', 'slow_drift', 'flatline', 'reset', 'commanded_change']
    channels = ['bus_current_a', 'batt_v', 'temp_battery_c', 'temp_panel_c']
    
    # Shuffle the event types and give each its own 220-minute window with a random start minute,
    # so neither the order nor the start times are predictable and events cannot overlap.
    random.shuffle(anomaly_types)
    max_dur = {'spike': 0, 'step_change': 150, 'slow_drift': 200, 'flatline': 180, 'reset': 30, 'commanded_change': 30}
    window = 220
    start_indices = []
    for i, etype in enumerate(anomaly_types):
        lo = 60 + i * window
        hi = lo + window - max_dur[etype] - 1
        start_indices.append(random.randint(lo, hi))

    events = []

    for i, start_idx in enumerate(start_indices):
        event_type = anomaly_types[i]
        start_ts = timestamps[start_idx]
        
        if event_type == 'spike':
            ch = 'bus_current_a'
            df.loc[start_idx, ch] += random.uniform(1.2, 1.8)
            end_ts = start_ts
            is_real = True
            
        elif event_type == 'step_change':
            ch = 'bus_current_a'
            duration = random.randint(60, 150)
            end_idx = min(start_idx + duration, 1439)
            df.loc[start_idx:end_idx, ch] += random.uniform(0.15, 0.30)
            end_ts = timestamps[end_idx]
            is_real = True
            
        elif event_type == 'slow_drift':
            ch = 'batt_v'
            duration = random.randint(180, 200)
            end_idx = min(start_idx + duration, 1439)
            drift_values = np.linspace(0, random.uniform(-0.5, -0.8), end_idx - start_idx + 1)
            df.loc[start_idx:end_idx, ch] += drift_values
            end_ts = timestamps[end_idx]
            is_real = True
            
        elif event_type == 'flatline':
            ch = 'temp_battery_c'
            duration = random.randint(90, 180)
            end_idx = min(start_idx + duration, 1439)
            stuck_val = df.loc[start_idx, ch]
            df.loc[start_idx:end_idx, ch] = stuck_val
            end_ts = timestamps[end_idx]
            is_real = True
            
        elif event_type == 'reset':
            ch = 'uptime_s, reset_count, mode'
            duration = 30
            end_idx = min(start_idx + duration, 1439)
            df.loc[start_idx:end_idx, 'uptime_s'] = np.arange(end_idx - start_idx + 1) * 60
            df.loc[start_idx:end_idx, 'reset_count'] += 1
            df.loc[start_idx:end_idx, 'mode'] = 'SAFE'
            end_ts = timestamps[end_idx]
            is_real = True
            
        elif event_type == 'commanded_change':
            ch = 'mode'
            duration = 30
            end_idx = min(start_idx + duration, 1439)
            df.loc[start_idx:end_idx, 'mode'] = 'PAYLOAD_ON'
            end_ts = timestamps[end_idx]
            is_real = False  # Commanded nominal action
            
        events.append({
            'event_id': i + 1,
            'type': event_type,
            'start_time': start_ts.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': end_ts.strftime('%Y-%m-%d %H:%M:%S'),
            'channel': ch,
            'is_real_anomaly': is_real
        })

    # Save blind dataset
    base_dir = out_dir or os.path.dirname(os.path.abspath(__file__))
    df.to_csv(os.path.join(base_dir, 'anomalous_blind.csv'), index=False)
    
    # Save key OUTSIDE repo context for integrity
    key_df = pd.DataFrame(events)
    key_path = key_path or os.path.expanduser('~/answer_key_blind.csv')
    key_df.to_csv(key_path, index=False)
    with open(key_path + '.seed.txt', 'w') as fh:
        fh.write(str(seed))
    
    print(f"Generated anomalous_blind.csv in {base_dir}")
    print(f"Answer key saved OUTSIDE the repo at: {key_path} (do not open it until your findings are written)")

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Generate a blind anomaly dataset; the answer key is written outside the repo.')
    ap.add_argument('--seed', type=int, default=None, help='optional; saved next to the key if omitted')
    ap.add_argument('--out-dir', default=None, help='where to write anomalous_blind.csv (default: this folder)')
    ap.add_argument('--key-path', default=None, help='where to write the key (default: ~/answer_key_blind.csv)')
    args = ap.parse_args()
    generate_blind_dataset(args.seed, args.out_dir, args.key_path)