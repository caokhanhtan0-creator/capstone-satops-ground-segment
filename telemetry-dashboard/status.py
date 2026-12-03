import math

import pandas as pd

STALE_THRESHOLD_SECONDS = 300

def get_status(field, value, limits):
    """
    Evaluates telemetry field status based on limits defined in limits.json.
    Returns: 'OK', 'MARGINAL', 'OUT_OF_RANGE', or 'NO_DATA'
    """
    if value is None:
        return 'NO_DATA'
    
    try:
        val = float(value)
        if math.isnan(val) or math.isinf(val):
            return 'NO_DATA'
    except (ValueError, TypeError):
        return 'NO_DATA'
        
    if field not in limits:
        return 'NO_DATA'
        
    lim = limits[field]
    nom_low = lim['nominal_low']
    nom_high = lim['nominal_high']
    out_low = lim['outer_low']
    out_high = lim['outer_high']
    
    # Check Nominal Band
    if nom_low <= val <= nom_high:
        return 'OK'
        
    # Check Outer Band
    if (out_low <= val < nom_low) or (nom_high < val <= out_high):
        return 'MARGINAL'
        
    # Outside Outer Band
    return 'OUT_OF_RANGE'


def freshness_state(latest_time, now, stale_seconds=STALE_THRESHOLD_SECONDS):
    """
    Decide how fresh the last frame is.
    latest_time: pandas Timestamp (naive UTC) or NaT/None if unknown.
    now: naive UTC datetime to compare against (passed in so tests can control it).
    Returns (state, age_seconds) where state is 'FRESH', 'STALE' or 'UNKNOWN'
    and age_seconds is None when the state is UNKNOWN.
    """
    if latest_time is None or pd.isna(latest_time) or not isinstance(latest_time, pd.Timestamp):
        return 'UNKNOWN', None
    age = (now - latest_time).total_seconds()
    return ('FRESH' if age <= stale_seconds else 'STALE'), age


def overall_banner(worst_status, freshness):
    """
    Decide the overall banner. Returns (level, text) where level is one of
    'error', 'warning', 'info', 'success' (matching Streamlit's st.* calls).
    Rule: never all-green when freshness is unknown.
    """
    if worst_status == 'OUT_OF_RANGE':
        return 'error', "🚨 OVERALL SYSTEM STATUS: OUT OF RANGE - IMMEDIATE ACTION REQUIRED!"
    if worst_status == 'MARGINAL':
        return 'warning', "⚠️ OVERALL SYSTEM STATUS: MARGINAL - WARNING DETECTED!"
    if worst_status == 'NO_DATA':
        return 'info', "⚪ OVERALL SYSTEM STATUS: NO DATA / INCOMPLETE TELEMETRY"
    if freshness == 'UNKNOWN':
        return 'warning', "⚠️ OVERALL SYSTEM STATUS: NOMINAL - FRESHNESS UNKNOWN"
    return 'success', "🟢 OVERALL SYSTEM STATUS: NOMINAL (ALL SYSTEMS OK)"
