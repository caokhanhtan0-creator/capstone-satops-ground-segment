import os
import pandas as pd
import numpy as np
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def load_config():
    with open(os.path.join(BASE_DIR, "baseline.json")) as f:
        base = json.load(f)
    with open(os.path.join(BASE_DIR, "thresholds.json")) as f:
        thresh = json.load(f)
    return base, thresh

def calculate_orbit_phase(df, period=95):
    """
    Anchor orbit phase to the first 0-to-1 transition of 'eclipse_predicted' using timestamp gaps.
    Returns phase Series based on elapsed minutes from anchor, or None if anchor cannot be found.
    """
    df_pos = df.reset_index(drop=True)
    
    if 'timestamp' not in df_pos.columns:
        return None
        
    try:
        ts = pd.to_datetime(df_pos['timestamp'], errors='coerce')
        if ts.isna().all():
            return None
    except Exception:
        return None

    if 'eclipse_predicted' in df_pos.columns:
        eclipse = df_pos['eclipse_predicted'].fillna(0).astype(int)
        transitions = np.where((eclipse == 1) & (eclipse.shift(1) == 0))[0]
        if len(transitions) > 0:
            anchor_idx = transitions[0]
            anchor_time = ts.iloc[anchor_idx]
            
            # Compute elapsed minutes from anchor time
            elapsed_minutes = (ts - anchor_time).dt.total_seconds() / 60.0
            # Handle potential negative elapsed time for rows before anchor
            phases = []
            for m in elapsed_minutes:
                if pd.isna(m):
                    phases.append(0)
                else:
                    phase_val = int(round(m)) % period
                    if phase_val < 0:
                        phase_val += period
                    phases.append(phase_val)
            return pd.Series(phases, index=df.index)
            
    # If no eclipse transition anchor can be found, return None to trigger NO_DATA
    return None

def run_health_checks(df, base, thresh):
    flags = []
    
    # Handle duplicate index safely by resetting index at the very beginning
    if df is not None and not df.empty:
        df = df.reset_index(drop=True)
    
    # Check data validity / NO_DATA conditions
    if df is None or df.empty or 'timestamp' not in df.columns:
        return pd.DataFrame([{
            "timestamp": None, 
            "channel": "ALL", 
            "check": "data_validity", 
            "severity": "NO_DATA", 
            "reason": "Empty dataset or missing timestamp column"
        }])
    
    df = df.copy()
    
    # Check minimum rows or invalid timestamps
    try:
        ts = pd.to_datetime(df['timestamp'], errors='coerce')
        if ts.isna().all() or len(df) < 10:
            return pd.DataFrame([{
                "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None, 
                "channel": "ALL", 
                "check": "data_validity", 
                "severity": "NO_DATA", 
                "reason": "Invalid timestamps or insufficient data rows (< 10)"
            }])
        
        bad_ts_indices = df[ts.isna()].index
        for idx in bad_ts_indices:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "timestamp",
                "check": "data_validity",
                "severity": "NO_DATA",
                "reason": "Unparseable or invalid timestamp format"
            })
    except Exception:
        return pd.DataFrame([{
            "timestamp": None, 
            "channel": "ALL", 
            "check": "data_validity", 
            "severity": "NO_DATA", 
            "reason": "Timestamp parsing failed completely"
        }])

    # Drop unparseable-timestamp rows (already flagged above), then enforce
    # time order and unique timestamps.

    df = df[~ts.isna()].copy()
    ts = ts[~ts.isna()]
    if not ts.is_monotonic_increasing:
        flags.append({
            "timestamp": str(df.iloc[0]['timestamp']),
            "channel": "timestamp",
            "check": "data_validity",
            "severity": "NO_DATA",
            "reason": "Rows were not in time order; sorted by timestamp before checking"
        })
        order = np.argsort(ts.values, kind="stable")
        df = df.iloc[order]
        ts = ts.iloc[order]
    dup = ts.duplicated().values
    if dup.any():
        flags.append({
            "timestamp": str(df.iloc[0]['timestamp']),
            "channel": "timestamp",
            "check": "data_validity",
            "severity": "NO_DATA",
            "reason": f"{int(dup.sum())} duplicate timestamps removed before checking"
        })
        df = df[~dup]
    df = df.reset_index(drop=True)
    if len(df) < 10:
        return pd.DataFrame(flags + [{
            "timestamp": str(df.iloc[0]['timestamp']) if len(df) else None,
            "channel": "ALL", "check": "data_validity", "severity": "NO_DATA",
            "reason": "Fewer than 10 usable rows after cleaning"}])
    
    # Add channel attitude_rate_dps
    target_channels = ['batt_v', 'solar_current_a', 'temp_panel_c', 'temp_battery_c', 'bus_current_a', 'attitude_rate_dps']
    
    # Robustness check for text/string stored numeric columns -> convert or flag NO_DATA
    for ch in target_channels:
        if ch in df.columns:
            converted = pd.to_numeric(df[ch], errors='coerce')
            if converted.isna().all() and not df[ch].isna().all():
                return pd.DataFrame([{
                    "timestamp": str(df.iloc[0]['timestamp']),
                    "channel": ch,
                    "check": "data_validity",
                    "severity": "NO_DATA",
                    "reason": f"Column {ch} contains non-numeric text data"
                }])
            df[ch] = converted

    available_channels = [ch for ch in target_channels if ch in df.columns]
    
    missing_channels = [ch for ch in target_channels if ch not in df.columns and ch != 'attitude_rate_dps']
    for ch in missing_channels:
        flags.append({
            "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None,
            "channel": ch,
            "check": "data_validity",
            "severity": "NO_DATA",
            "reason": f"Required telemetry channel {ch} is completely missing from dataset"
        })
    
    if not available_channels:
        res_df = pd.DataFrame(flags)
        return res_df if not res_df.empty else pd.DataFrame([{
            "timestamp": None, 
            "channel": "ALL", 
            "check": "data_validity", 
            "severity": "NO_DATA", 
            "reason": "No target telemetry channels found in dataset"
        }])
    
    for ch in available_channels:
        if df[ch].isna().all():
            flags.append({
                "timestamp": str(df.iloc[0]['timestamp']),
                "channel": ch,
                "check": "data_validity",
                "severity": "NO_DATA",
                "reason": f"Channel {ch} contains only NaN values"
            })
        else:
            nan_blocks = df[ch].isna()
            if nan_blocks.any():
                first_nan_idx = nan_blocks[nan_blocks].index[0]
                flags.append({
                    "timestamp": str(df.loc[first_nan_idx, 'timestamp']),
                    "channel": ch,
                    "check": "data_validity",
                    "severity": "NO_DATA",
                    "reason": f"Channel {ch} contains internal NaN data blocks"
                })

    if 'uptime_s' not in df.columns:
        flags.append({
            "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None,
            "channel": "uptime_s",
            "check": "counter_rule",
            "severity": "NO_DATA",
            "reason": "Missing uptime_s column: counter rules silently skipped"
        })
    else:
        df['uptime_s'] = pd.to_numeric(df['uptime_s'], errors='coerce')
        
    if 'mode' not in df.columns:
        flags.append({
            "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None,
            "channel": "mode",
            "check": "flag_rule",
            "severity": "NO_DATA",
            "reason": "Missing mode column: flag rules silently skipped"
        })

    if 'reset_count' in df.columns:
        df['reset_count'] = pd.to_numeric(df['reset_count'], errors='coerce')
        reset_diff = df['reset_count'].diff()
        # In normal operation reset_count never changes: ANY change is an event (an increase is the real reset).
        for idx in df[(reset_diff != 0) & reset_diff.notna()].index:
            direction = "increased" if reset_diff.loc[idx] > 0 else "decreased"
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "reset_count",
                "check": "counter_rule",
                "severity": "OUT_OF_RANGE",
                "reason": f"Reset count {direction} by {abs(reset_diff.loc[idx]):g}"
            })

    # Compute orbit phase using timestamp anchor
    phase_series = calculate_orbit_phase(df, period=95)
    if phase_series is None:
        return pd.DataFrame([{
            "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None,
            "channel": "ALL",
            "check": "data_validity",
            "severity": "NO_DATA",
            "reason": "Could not anchor orbit phase: missing eclipse transition or invalid timestamps"
        }])
    
    df['minute_of_orbit'] = phase_series
    
    # 1. Residual Z-Score & Immediate Spike Check (Renamed check conceptually or kept clean)
    k = thresh['zscore_k']
    N = thresh['persistence_samples']
    spike_threshold = thresh.get('spike_threshold', 10.0)
    
    for ch in available_channels:
        if ch not in base or df[ch].isna().all():
            continue
        
        res_std = base[ch].get('residual_std', 0.0)
        if res_std == 0.0:
            flags.append({
                "timestamp": str(df.iloc[0]['timestamp']) if not df.empty else None,
                "channel": ch,
                "check": "baseline_validity",
                "severity": "NO_DATA",
                "reason": f"Channel {ch} has residual_std == 0.0 (dead baseline). Residual checks skipped with NO_DATA status."
            })
            continue
            
        profile = {int(m): v for m, v in base[ch]['orbit_profile'].items()}
        mapped_profile = df['minute_of_orbit'].map(profile).fillna(base[ch]['global_mean'])
        residual = df[ch] - mapped_profile
        z_score = (residual / res_std).abs()
        
        spike_mask = z_score > spike_threshold
        for idx in df[spike_mask].index:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": ch,
                "check": "large_residual",
                "severity": "OUT_OF_RANGE",
                "reason": f"Immediate spike detected: Residual Z-Score {z_score.loc[idx]:.2f} > {spike_threshold}"
            })
            
        persist_mask = (z_score > k).rolling(window=N, min_periods=N).sum() >= N
        for idx in df[persist_mask].index:
            if not spike_mask.loc[idx]:
                flags.append({
                    "timestamp": str(df.loc[idx, 'timestamp']),
                    "channel": ch,
                    "check": "residual_zscore",
                    "severity": "OUT_OF_RANGE",
                    "reason": f"Residual Z-Score {z_score.loc[idx]:.2f} > {k} for {N} samples"
                })

    # Check attitude rate step-changes by comparing the median of the 3 most recent samples 
    # against the median of the 30 preceding samples to detect persistent level shifts.
    if 'attitude_rate_dps' in df.columns and not df['attitude_rate_dps'].isna().all():
        win_ref = thresh.get('attitude_ref_window', 30)
        thresh_step = thresh.get('attitude_step_dps', 0.03)

        # Compute rolling medians for the reference baseline window and current samples
        before = df['attitude_rate_dps'].shift(1).rolling(win_ref, min_periods=win_ref // 2).median()
        now = df['attitude_rate_dps'].rolling(3).median()
        dev = now - before

        # Identify the rising edge (start) of the step anomaly to log a single flag per event
        step_mask = (dev.abs() > thresh_step).fillna(False)
        run_start = step_mask & ~step_mask.shift(1, fill_value=False)

        for idx in df.index[run_start]:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "attitude_rate_dps",
                "check": "attitude_step_rule",
                "severity": "OUT_OF_RANGE",
                "reason": f"Attitude rate level changed by {dev.loc[idx]:+.3f} dps (from ~{before.loc[idx]:.3f} to ~{now.loc[idx]:.3f}); threshold {thresh_step} dps"
            })

    # Solar peak trend rule: Compare each complete orbit's peak current against the 
    # previous complete orbit based on elapsed time to safely handle data gaps.
    if 'solar_current_a' in df.columns and not df['solar_current_a'].isna().all():
        ts = pd.to_datetime(df['timestamp'], errors='coerce')
        elapsed_min = (ts - ts.iloc[0]).dt.total_seconds().to_numpy() / 60.0
        orbit_id = pd.Series((elapsed_min // 95).astype(int), index=df.index)
        
        min_rows = thresh.get('solar_min_orbit_rows', 80)
        ratio_thr = thresh.get('solar_peak_ratio', 0.85)
        prev_peak = None

        for oid, rows in df.groupby(orbit_id):
            solar = rows['solar_current_a']
            if solar.notna().sum() < min_rows:
                continue  # Skip incomplete orbits to avoid false peaks
            
            peak = solar.max()
            if prev_peak and peak / prev_peak < ratio_thr:
                flags.append({
                    "timestamp": str(df.loc[solar.idxmax(), 'timestamp']),
                    "channel": "solar_current_a",
                    "check": "solar_peak_trend_rule",
                    "severity": "OUT_OF_RANGE",
                    "reason": f"Orbit peak {peak:.2f} A is {peak / prev_peak:.2f}x previous orbit's {prev_peak:.2f} A (limit {ratio_thr})"
                })
            prev_peak = peak

    flatline_channels = ['temp_battery_c', 'temp_panel_c', 'batt_v', 'bus_current_a']
    for ch in flatline_channels:
        if ch in df.columns and not df[ch].isna().all():
            window_size = thresh.get('flatline_window', 10)
            roll_std = df[ch].rolling(window=window_size).std()
            # Stricter threshold for bus_current_a due to tiny noise
            std_thresh = 0.0001 if ch == 'bus_current_a' else thresh.get('flatline_std_threshold', 0.001)
            flat_mask = roll_std < std_thresh
            for idx in df[flat_mask].dropna().index:
                flags.append({
                    "timestamp": str(df.loc[idx, 'timestamp']),
                    "channel": ch,
                    "check": "flatline",
                    "severity": "MARGINAL",
                    "reason": f"Channel frozen (rolling std {roll_std.loc[idx]:.5f} < threshold)"
                })
            
    # 3. Counter & Flag Rules
    if 'uptime_s' in df.columns and not df['uptime_s'].isna().all():
        uptime_diff = df['uptime_s'].diff()
        # Uptime must advance by exactly the wall-clock time between rows (gaps in telemetry included).
        elapsed_s = pd.to_datetime(df['timestamp'], errors='coerce').diff().dt.total_seconds()
        mismatch = (uptime_diff - elapsed_s).abs()
        tol = thresh.get('uptime_tolerance_s', 5)
        for idx in df[uptime_diff < 0].index:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "uptime_s",
                "check": "counter_rule",
                "severity": "OUT_OF_RANGE",
                "reason": f"Uptime reset detected (dropped by {abs(uptime_diff.loc[idx])} s)"
            })

        for idx in df[(mismatch > tol) & (uptime_diff >= 0)].index:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "uptime_s",
                "check": "counter_rule",
                "severity": "OUT_OF_RANGE",
                "reason": f"Uptime advanced {uptime_diff.loc[idx]:g} s but {elapsed_s.loc[idx]:g} s elapsed"
            })
            
    if 'mode' in df.columns:
        mode_clean = df['mode'].astype(str).str.strip().str.upper()
        expected = [m.upper() for m in thresh.get('expected_modes', ['NOMINAL', 'COMMANDED_PASS'])]
        for idx in df[mode_clean == 'SAFE'].index:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "mode",
                "check": "flag_rule",
                "severity": "OUT_OF_RANGE",
                "reason": "Unscheduled SAFE mode entry detected"
            })
            
        # Anything that is neither expected nor SAFE (typo, NaN, new mode) must not pass silently
        unknown = ~mode_clean.isin(expected + ['SAFE'])
        for idx in df[unknown].index:
            flags.append({
                "timestamp": str(df.loc[idx, 'timestamp']),
                "channel": "mode",
                "check": "flag_rule",
                "severity": "MARGINAL",
                "reason": f"Unrecognised mode value '{df.loc[idx, 'mode']}'"
            })

    res_df = pd.DataFrame(flags)
    return res_df if not res_df.empty else pd.DataFrame(columns=["timestamp", "channel", "check", "severity", "reason"])

if __name__ == "__main__":
    base, thresh = load_config()
    data_path = os.path.join(BASE_DIR, "anomalous.csv")
    if os.path.exists(data_path):
        df_test = pd.read_csv(data_path)
        results = run_health_checks(df_test, base, thresh)
        print(results.to_string())
    else:
        print(f"File not found: {data_path}")