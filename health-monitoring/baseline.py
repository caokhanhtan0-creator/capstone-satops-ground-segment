import os
import pandas as pd
import numpy as np
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def calculate_orbit_phase(df, period=95):
    """
    Anchor orbit phase to the first 0-to-1 transition of 'eclipse_predicted'.
    If not available, fallback to index-based modulo.
    """
    if 'eclipse_predicted' in df.columns:
        eclipse = df['eclipse_predicted'].fillna(0).astype(int)
        # Find first 0 -> 1 transition
        transitions = df[(eclipse == 1) & (eclipse.shift(1) == 0)].index
        if len(transitions) > 0:
            start_idx = transitions[0]
            # Assign minute of orbit relative to this transition
            phases = []
            for i in range(len(df)):
                if i < start_idx:
                    # Backward extrapolation wrapping around period
                    phases.append((period - ((start_idx - i) % period)) % period)
                else:
                    phases.append((i - start_idx) % period)
            return pd.Series(phases, index=df.index)
    
    # Fallback if no eclipse column or transition
    return pd.Series(np.arange(len(df)) % period, index=df.index)

def generate_baseline():
    normal_csv_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(os.path.join(BASE_DIR, "normal.csv"))
    df['minute_of_orbit'] = calculate_orbit_phase(df, period=95)
    
    analog_channels = ['batt_v', 'solar_current_a', 'temp_panel_c', 'temp_battery_c', 'bus_current_a']
    baseline_data = {}
    
    print(f"{'Channel':<15} | {'Global Std':<10} | {'Residual Std':<12} | {'Ratio (G/R)':<10}")
    print("-" * 55)
    
    for ch in analog_channels:
        if ch not in df.columns:
            continue
        global_mean = float(df[ch].mean())
        global_std = float(df[ch].std())
        median_val = float(df[ch].median())
        mad_val = float((df[ch] - median_val).abs().median())
        
        # Orbit Profile indexing by minute-of-orbit
        orbit_profile = df.groupby('minute_of_orbit')[ch].mean().to_dict()
        
        # Residuals calculation
        residuals = df[ch] - df['minute_of_orbit'].map(orbit_profile)
        residual_std = float(residuals.std())
        
        max_diff = float(df[ch].diff().abs().max())
        min_rolling_std = float(df[ch].rolling(window=10).std().dropna().min()) if len(df) >= 10 else 0.0
        
        baseline_data[ch] = {
            "global_mean": global_mean,
            "global_std": global_std,
            "median": median_val,
            "mad": mad_val,
            "orbit_profile": {str(k): v for k, v in orbit_profile.items()},
            "residual_std": residual_std,
            "max_sample_diff": max_diff,
            "min_rolling_std_10": min_rolling_std
        }
        
        ratio = global_std / residual_std if residual_std > 0 else 1.0
        print(f"{ch:<15} | {global_std:<10.4f} | {residual_std:<12.4f} | {ratio:<10.2f}")
        
    with open(os.path.join(BASE_DIR, "baseline.json"), "w") as f:
        json.dump(baseline_data, f, indent=4)
        
    print("\nSaved baseline parameters to baseline.json")

if __name__ == "__main__":
    generate_baseline()