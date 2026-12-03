"""
Refonte Learning - Satellite Operations Specialist
Session 19: Baseline Relearning Utility

Re-calculates orbital baseline statistics using sufficient pre-fault telemetry.
Enforces strict checks to prevent zero-variance profiles and dead baselines.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
STAGE1_PATH = SCRIPT_DIR / "stages" / "stage1.csv"
CHANNELS = ["batt_v", "solar_current_a", "temp_panel_c", "temp_battery_c", "bus_current_a"]
PERIOD = 95
ATT_STEP_LIMIT = 0.05


def calculate_orbit_phase(df, period=PERIOD):
    """Anchor orbit phase to the first eclipse 0->1 transition."""
    ecl = df["eclipse_predicted"].fillna(0).astype(int)
    starts = np.where((ecl == 1) & (ecl.shift(1) == 0))[0]
    if len(starts) == 0:
        raise ValueError("No eclipse 0->1 transition found; cannot anchor phase.")
    return pd.Series((np.arange(len(df)) - starts[0]) % period, index=df.index)


def relearn_baseline(clean_rows, output_path, stage1_path=STAGE1_PATH):
    """Relearns baseline configuration using verified clean pre-fault telemetry."""
    df_full = pd.read_csv(stage1_path)
    
    # Validate the number of clean rows
    if clean_rows < PERIOD or clean_rows > len(df_full):
        raise ValueError(f"Invalid --clean-rows value: {clean_rows}.")
    
    df = df_full.iloc[:clean_rows].copy()

    # Reject window if attitude rate step indicates the fault is present
    att = df["attitude_rate_dps"]
    if att.max() - att.min() > ATT_STEP_LIMIT:
        raise ValueError("Window contains fault data; shorten --clean-rows.")

    df["phase"] = calculate_orbit_phase(df)
    n_min = int(df.groupby("phase").size().min())

    out = {}
    print(f"{'channel':<16} {'global_std':>10} {'noise_std':>10} {'resid_std':>10}")
    
    for ch in CHANNELS:
        profile = df.groupby("phase")[ch].mean()
        
        # Compute pooled within-phase variance for accurate noise estimation
        groups = [g[ch].to_numpy() for _, g in df.groupby("phase") if len(g) >= 2]
        dof = sum(len(g) - 1 for g in groups)
        if dof == 0:
            raise ValueError(f"Insufficient phase samples for channel {ch}.")
            
        noise_std = float(np.sqrt(sum(((g - g.mean()) ** 2).sum() for g in groups) / dof))
        resid_std = noise_std * float(np.sqrt(1 + 1 / n_min))
        med = float(df[ch].median())

        out[ch] = {
            "global_mean": float(df[ch].mean()),
            "global_std": float(df[ch].std()),
            "median": med,
            "mad": float((df[ch] - med).abs().median()),
            "orbit_profile": {str(int(k)): float(v) for k, v in profile.items()},
            "residual_std": resid_std,
            "max_sample_diff": float(df[ch].diff().abs().max()),
            "min_rolling_std_10": float(df[ch].rolling(10).std().dropna().min()),
        }
        print(f"{ch:<16} {df[ch].std():>10.4f} {noise_std:>10.4f} {resid_std:>10.4f}")

    # Save the generated baseline dictionary to JSON
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(out, indent=4), encoding="utf-8")
    print(f"\nSaved baseline to {output_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clean-rows", type=int, required=True, help="Number of leading verified clean rows")
    ap.add_argument("--output", type=Path, default=SCRIPT_DIR / "baseline.json")
    args = ap.parse_args()
    relearn_baseline(args.clean_rows, args.output)