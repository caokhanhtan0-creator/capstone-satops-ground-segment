"""
Session 19: Health check validation on stage1.csv.
Ensures the detector catches the actual fault without false alarms on clean data.
Run from anywhere using: pytest anomaly-scenario
"""
import json
import sys
from pathlib import Path
import pandas as pd
import pytest

# Setup directory paths and import modules from health-monitoring
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "health-monitoring"))
sys.path.insert(0, str(HERE))
from health_check import run_health_checks  # noqa: E402
from relearn_baseline import relearn_baseline  # noqa: E402

STAGE1 = HERE / "stages" / "stage1.csv"
ONSET = pd.Timestamp("2026-10-09 02:04:00")  # Anomaly onset timestamp from telemetry inspection
CLEAN_ROWS = 124                            # Number of clean pre-fault rows


@pytest.fixture(scope="module")
def flags(tmp_path_factory):
    """Fixture to relearn baseline and run health checks on stage1 telemetry."""
    out = tmp_path_factory.mktemp("bl") / "baseline.json"
    relearn_baseline(CLEAN_ROWS, out, STAGE1)
    base = json.loads(out.read_text())
    thresh = json.loads((HERE.parent / "health-monitoring" / "thresholds.json").read_text())
    
    # Execute checks and parse timestamps
    f = run_health_checks(pd.read_csv(STAGE1), base, thresh)
    f["t"] = pd.to_datetime(f["timestamp"])
    return f


def test_no_flags_before_the_fault(flags):
    """Verify that no false alarms are triggered prior to the anomaly onset."""
    assert len(flags[flags.t < ONSET]) == 0


def test_attitude_step_flagged_within_five_minutes(flags):
    """Verify attitude step rule triggers exactly once within 5 minutes of onset."""
    att = flags[flags.check == "attitude_step_rule"]
    assert len(att) == 1, "Must generate one flag per step event, not per sample"
    assert ONSET - pd.Timedelta(minutes=1) <= att.t.iloc[0] <= ONSET + pd.Timedelta(minutes=5)


def test_solar_decay_flagged(flags):
    """Verify solar peak trend degradation is detected post-onset."""
    assert (flags.check == "solar_peak_trend_rule").any()
    assert (flags[flags.channel == "solar_current_a"].t >= ONSET).all()


def test_power_bus_channels_not_blamed(flags):
    """Ensure nominal power channels are not falsely flagged as out of range."""
    assert not flags.channel.isin(["bus_current_a", "batt_v"]).any()


def test_dead_baseline_refused(tmp_path):
    """Ensure invalid baseline windows (containing faults or too short) are rejected."""
    with pytest.raises(ValueError):
        relearn_baseline(190, tmp_path / "b.json", STAGE1)  # Window contains fault data
    with pytest.raises(ValueError):
        relearn_baseline(50, tmp_path / "b.json", STAGE1)   # Window is shorter than one orbit