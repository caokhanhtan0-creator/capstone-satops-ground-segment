import os
import pandas as pd
import pytest
from health_check import run_health_checks, load_config, calculate_orbit_phase

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

@pytest.fixture
def config():
    return load_config()

def test_normal_file_cut_from_row_37(config):
    """
    Test 1: Normal file with the first 37 rows removed and reset_index must yield 0 flags.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path)
    df_cut = df.iloc[37:].reset_index(drop=True)
    
    results = run_health_checks(df_cut, base, thresh)
    
    assert results.empty or len(results) == 0, f"Expected 0 flags on cut normal file, got {len(results)}"

def test_unsliced_index_phase(config):
    """
    Test 1.1 (Reviewer 2.1): Normal file sliced without reset_index.
    Validates that the positional phase calculation avoids massive false flags.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path)
    df_cut = df.iloc[37:]  # Sliced without reset_index intentionally
    
    results = run_health_checks(df_cut, base, thresh)
    
    # Should yield 0 flags or no out-of-range critical anomalies because phase calculation is positional
    critical_flags = results[results['severity'] == 'OUT_OF_RANGE'] if not results.empty else pd.DataFrame()
    assert len(critical_flags) == 0, f"Expected 0 critical flags on unsliced-index normal file, got {len(critical_flags)}"

def test_empty_dataset(config):
    """
    Test 2: An empty dataframe must return NO_DATA severity.
    """
    base, thresh = config
    df_empty = pd.DataFrame(columns=['timestamp', 'batt_v'])
    
    results = run_health_checks(df_empty, base, thresh)
    
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_missing_timestamp_column(config):
    """
    Test 3: Missing timestamp column must return NO_DATA severity.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path).drop(columns=['timestamp'])
    
    results = run_health_checks(df, base, thresh)
    
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_nan_column_handling(config):
    """
    Test 4: Channels completely filled with NaN must be reported as NO_DATA.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path)
    df['batt_v'] = float('nan')
    
    results = run_health_checks(df, base, thresh)
    
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_insufficient_rows(config):
    """
    Test 5: Dataset with fewer than 10 rows must trigger NO_DATA.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path).head(5)
    
    results = run_health_checks(df, base, thresh)
    
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_unparseable_timestamp(config):
    """
    Test 6 (Reviewer 2.2): Unparseable timestamp in an otherwise valid file triggers NO_DATA/warning row.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path).head(20)
    df.loc[5, 'timestamp'] = "INVALID_TIMESTAMP_STRING"
    
    results = run_health_checks(df, base, thresh)
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_missing_channels(config):
    """
    Test 7 (Reviewer 2.2): Missing core telemetry channel reports NO_DATA warning row.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path).head(20).drop(columns=['batt_v'])
    
    results = run_health_checks(df, base, thresh)
    assert not results.empty
    assert "NO_DATA" in results['severity'].values

def test_data_gap_handling(config):
    """
    Test 8 (Reviewer 4 - Step 1): Delete 10 rows from the middle of normal.csv (simulating telecommand pass gap).
    Must yield 0 flags when phase calculation is correctly timestamp-based.
    """
    base, thresh = config
    file_path = os.path.join(BASE_DIR, "normal.csv")
    df = pd.read_csv(file_path)
    
    # Drop 10 rows from the middle (rows 300 to 309) and reset index
    df_gap = df.drop(index=range(300, 310)).reset_index(drop=True)
    
    results = run_health_checks(df_gap, base, thresh)
    
    # Expect 0 flags on a healthy spacecraft, even with data gaps
    assert results.empty or len(results) == 0, f"Expected 0 flags on gap-affected normal file, got {len(results)}"

def _normal():
    return pd.read_csv(os.path.join(BASE_DIR, "normal.csv"))

def _bad(results):
    sev = ['OUT_OF_RANGE', 'MARGINAL']
    return results[results['severity'].isin(sev)] if len(results) else results

def test_shuffled_rows_do_not_cause_false_alarms(config):
    base, thresh = config
    res = run_health_checks(_normal().sample(frac=1, random_state=1), base, thresh)
    assert len(_bad(res)) == 0
    assert (res['severity'] == 'NO_DATA').any()

def test_reset_count_increase_is_flagged(config):
    base, thresh = config
    df = _normal()
    df.loc[800:, 'reset_count'] = 1  # uptime untouched
    res = run_health_checks(df, base, thresh)
    hits = res[res['channel'] == 'reset_count']
    assert len(hits) == 1 and hits.iloc[0]['timestamp'] == df.loc[800, 'timestamp']

def test_unknown_mode_is_flagged_but_commanded_pass_is_not(config):
    base, thresh = config
    df = _normal()
    df.loc[500:, 'mode'] = 'COMMANDED_PASS'
    assert len(_bad(run_health_checks(df, base, thresh))) == 0
    df.loc[500:, 'mode'] = 'STANDBY'
    assert (run_health_checks(df, base, thresh)['channel'] == 'mode').any()

def test_uptime_jump_is_flagged(config):
    base, thresh = config
    df = _normal()
    df.loc[500:, 'uptime_s'] += 99999
    res = run_health_checks(df, base, thresh)
    assert (res['channel'] == 'uptime_s').sum() == 1

def test_duplicate_timestamps_are_reported_not_misread(config):
    base, thresh = config
    df = _normal()
    df = pd.concat([df, df.iloc[100:130]]).sort_values('timestamp', kind='stable')
    results = run_health_checks(df, base, thresh)
    assert len(_bad(results)) == 0
    assert results['reason'].str.contains('duplicate').any()

def test_frozen_bus_current_is_flagged(config):
    base, thresh = config
    df = _normal(); df.loc[600:, 'bus_current_a'] = 0.35
    results = run_health_checks(df, base, thresh)
    assert ((results['channel'] == 'bus_current_a') & (results['check'] == 'flatline')).any()

def test_known_events_are_caught(config):
    base, thresh = config
    # the spike AND the drift
    df = pd.read_csv(os.path.join(BASE_DIR, "anomalous.csv"))
    res = run_health_checks(df, base, thresh)
    t = pd.to_datetime(res['timestamp'])
    assert ((res['channel'] == 'bus_current_a') & (t >= '2026-10-09 02:00')).any()
    assert ((res['channel'] == 'batt_v') & (t >= '2026-10-09 10:00')).any()

def test_duplicate_timestamps(config):
    base, thresh = config
    df = _normal()
    df = pd.concat([df, df.iloc[100:130]]).sort_values('timestamp', kind='stable')
    results = run_health_checks(df, base, thresh)
    assert len(_bad(results)) == 0
    assert results['reason'].str.contains('duplicate').any()

def test_uptime_jump_and_freeze_are_flagged(config):
    base, thresh = config
    df = _normal()
    df = _normal(); df.loc[500:, 'uptime_s'] = 30000
    res = run_health_checks(df, base, thresh)
    assert (res['channel'] == 'uptime_s').sum() > 100

def test_no_flags_on_regenerated_holdout(config, tmp_path):
    import subprocess, sys
    base, thresh = config
    subprocess.run([sys.executable, os.path.join(BASE_DIR, "make_data.py"), "--seed", "99",
                    "--shift", "17", "--out-dir", str(tmp_path)], check=True, capture_output=True)
    results = run_health_checks(pd.read_csv(tmp_path / "normal.csv"), base, thresh)
    assert len(results) == 0
