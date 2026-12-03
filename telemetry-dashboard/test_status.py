import pytest
import json
import os
import csv
from datetime import datetime, timedelta, timezone

import pandas as pd
from status import get_status, freshness_state, overall_banner

@pytest.fixture
def limits():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    limits_path = os.path.join(base_dir, "limits.json")
    with open(limits_path, "r", encoding="utf-8") as f:
        return json.load(f)

def test_nominal_values(limits):
    assert get_status('vbat_v', 4.04, limits) == 'OK'
    assert get_status('obc_temp_c', 0.0, limits) == 'OK'

def test_exact_boundary_values(limits):
    assert get_status('vbat_v', 3.70, limits) == 'OK'
    assert get_status('vbat_v', 4.20, limits) == 'OK'

def test_marginal_values(limits):
    assert get_status('vbat_v', 3.50, limits) == 'MARGINAL'
    assert get_status('vbat_v', 4.25, limits) == 'MARGINAL'

def test_out_of_range_values(limits):
    assert get_status('vbat_v', 2.50, limits) == 'OUT_OF_RANGE'
    assert get_status('vbat_v', 4.50, limits) == 'OUT_OF_RANGE'

def test_no_data_and_invalid_inputs(limits):
    assert get_status('vbat_v', None, limits) == 'NO_DATA'
    assert get_status('vbat_v', 'ERR', limits) == 'NO_DATA'
    assert get_status('vbat_v', float('nan'), limits) == 'NO_DATA'
    assert get_status('unknown_field', 10, limits) == 'NO_DATA'

NOW = datetime(2026, 10, 10, 12, 0, 0)


def test_freshness_fresh_stale_unknown():
    assert freshness_state(pd.Timestamp(NOW - timedelta(seconds=10)), NOW)[0] == 'FRESH'
    assert freshness_state(pd.Timestamp(NOW - timedelta(seconds=300)), NOW)[0] == 'FRESH'
    assert freshness_state(pd.Timestamp(NOW - timedelta(seconds=301)), NOW)[0] == 'STALE'
    assert freshness_state(pd.Timestamp(NOW - timedelta(days=2)), NOW)[0] == 'STALE'
    assert freshness_state(pd.NaT, NOW) == ('UNKNOWN', None)
    assert freshness_state(None, NOW) == ('UNKNOWN', None)


def test_banner_never_green_when_freshness_unknown():
    level, text = overall_banner('OK', 'UNKNOWN')
    assert level == 'warning' and 'FRESHNESS UNKNOWN' in text
    assert overall_banner('OK', 'FRESH')[0] == 'success'
    assert overall_banner('OK', 'STALE')[0] == 'success'  # staleness is shown in the freshness bar


def test_banner_worst_status_wins():
    assert overall_banner('OUT_OF_RANGE', 'FRESH')[0] == 'error'
    assert overall_banner('MARGINAL', 'UNKNOWN')[0] == 'warning'
    assert overall_banner('NO_DATA', 'FRESH')[0] == 'info'


# ---- tests that run the real app.py through Streamlit's AppTest ----

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")


def _run_app(filename, monkeypatch=None):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at = AppTest.from_file(APP, default_timeout=30).run()
    box = at.sidebar.selectbox[0]
    match = [o for o in box.options if o.replace("\\", "/").endswith("/" + filename)]
    assert match, f"{filename} not offered in the sidebar"
    box.set_value(match[0]).run()
    assert not at.exception
    return at


def test_app_unknown_timestamp_is_not_green():
    at = _run_app("single_row.csv")
    assert any("FRESHNESS UNKNOWN" in w.value for w in at.warning)
    assert not any("ALL SYSTEMS OK" in s.value for s in at.success)


def test_app_fault_files_show_expected_banner():
    assert any("OUT OF RANGE" in e.value for e in _run_app("fault_out_of_range.csv").error)
    assert any("MARGINAL" in w.value for w in _run_app("fault_marginal.csv").warning)
    assert any("NO DATA" in i.value for i in _run_app("missing_column.csv").info)
    assert any("CRITICAL" in e.value for e in _run_app("empty.csv").error)


def test_app_integer_fields_display_their_values():
    df = _run_app("single_row.csv").dataframe[0].value
    values = dict(zip(df["Field"], df["Value"]))
    assert values["reset_count"].startswith("6")
    assert values["uptime_s"].startswith("1062664")


@pytest.mark.parametrize("age_seconds, expected", [(30, "FRESH"), (1800, "STALE")])
def test_app_freshness_built_at_test_time(tmp_path, monkeypatch, age_seconds, expected):
    ts = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=age_seconds)).strftime("%Y-%m-%d %H:%M:%S")
    (tmp_path / "now_case.csv").write_text(
        "timestamp,callsign,vbat_v,obc_temp_c,uptime_s,reset_count\n"
        f"{ts},ROBUSTA-1U FX6FRB,4.04,0.0,1062664,6\n", encoding="utf-8")
    monkeypatch.setenv("TELEMETRY_EXTRA_DIR", str(tmp_path))
    at = _run_app("now_case.csv")
    assert any(expected in m.value for m in at.metric)


def test_parsed_values_assertion():
    """
    Regression Test Note (Round 2 Review):
    This test verifies that the automated parser output matches the hand-decoded values 
    from raw hex bytes. Note that this proves parser consistency with baseline layout 
    assumptions, but does not guarantee ICD field offset correctness.
    """
    from parse_log import parse_hexdump, OUTPUT_CSV
    parse_hexdump()
    
    assert os.path.exists(OUTPUT_CSV)
    
    with open(OUTPUT_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        
    assert len(rows) > 0
    row = rows[0]
    
    # Assert parsed telemetry values against verified hand-decode baselines
    assert int(row["reset_count"]) == 6
    assert float(row["vbat_v"]) == 4.04
    assert int(row["uptime_s"]) == 1062664
    assert float(row["obc_temp_c"]) == 0.0
    assert "ROBUSTA-1U FX6FRB" in row["callsign"]


def test_app_missing_timestamp_and_missing_column_renders_without_crash(tmp_path, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    f_single = tmp_path / "single_no_ts.csv"
    f_single.write_text("batt_v,bus_current_a\n9.50,1.20\n", encoding="utf-8")

    f_missing = tmp_path / "missing_col_no_ts.csv"
    f_missing.write_text("bus_current_a,panel_temp_c\n1.10,22.0\n", encoding="utf-8")

    monkeypatch.setenv("TELEMETRY_EXTRA_DIR", str(tmp_path))
    app_path = str((Path(__file__).resolve().parent / "app.py"))
    for csv_file in (f_single, f_missing):
        at = AppTest.from_file(app_path)
        at.run()
        at.sidebar.selectbox[0].set_value(str(csv_file)).run()
        assert not at.exception, f"Uncaught exception on {csv_file.name}: {at.exception}"
        assert len(at.success) == 0
