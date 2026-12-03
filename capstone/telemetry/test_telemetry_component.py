"""Known-answer unit tests (positive, negative, boundary, and drift) for capstone telemetry."""
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from capstone.scope_numbers.compute_orbit_contacts import analytical_metrics
from capstone.telemetry.detector import detect_telemetry
from capstone.telemetry.build_orbit_baseline import BASELINE_SEEDS
from capstone.telemetry.generate_simulated_telemetry import generate_run
from capstone.telemetry.make_data import DEV_CASES, DEV_FILE, FIELDS, write_case
from capstone.telemetry.run_evaluation import check_requirements, score_case

HERE = Path(__file__).resolve().parent
LIMITS = HERE / "limits.json"
THRESH = HERE / "thresholds.json"
BASELINE = json.loads((HERE / "orbit_baseline.json").read_text(encoding="utf-8"))


def _write_rows(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "timestamp_utc",
        "batt_v",
        "bus_current_a",
        "panel_temp_c",
        "bus_temp_c",
        "attitude_rate_dps",
        "mode",
        "reset_count",
        "uptime_s",
        "crc_ok",
        "rssi_dbm",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _base_row(idx: int, t0: datetime) -> dict:
    return {
        "timestamp_utc": (t0 + timedelta(seconds=60 * idx)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "batt_v": 12.10,
        "bus_current_a": 1.10,
        "panel_temp_c": 10.0 + 0.1 * idx,
        "bus_temp_c": BASELINE["mean_by_phase"][idx % BASELINE["orbit_steps"]],
        "attitude_rate_dps": 0.15,
        "mode": "NOMINAL",
        "reset_count": 0,
        "uptime_s": 1000 + 60 * idx,
        "crc_ok": 1,
        "rssi_dbm": -88.0,
    }


def test_negative_nominal_no_false_alarms(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(15)]
    p = tmp_path / "nom.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    assert flags == []


def test_boundary_exact_limits_not_flagged(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(6)]
    for i in range(6):
        rows[i]["batt_v"] = 11.40 if i % 2 == 0 else 12.60
    p = tmp_path / "boundary.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    assert flags == []


def test_positive_range_check_and_battery_sag(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(8)]
    for i in range(3, 8):
        rows[i]["batt_v"] = 10.80
    p = tmp_path / "sag.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    reasons = [r for f in flags for r in f["reasons"]]
    assert "out_of_range:batt_v" in reasons
    assert flags[-1]["domain"] == "spacecraft"


def test_positive_drift_inside_limits(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(30)]
    # drift ADDED to the normal orbit curve, 0.35 degC/min from step 10
    for i in range(10, 30):
        rows[i]["bus_temp_c"] = round(rows[i]["bus_temp_c"] + 0.35 * (i - 10), 2)
    assert max(r["bus_temp_c"] for r in rows) < 40.0  # still inside the plain range limit
    p = tmp_path / "drift_inside.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    drift = [f for f in flags if "slow_drift:bus_temp_c" in f["reasons"]]
    assert drift and drift[0]["row_index"] - 10 <= 15  # within 15 min of onset
    assert not any(f["row_index"] < 10 for f in flags)


def test_normal_orbit_warmup_is_not_drift() -> None:
    """The old window rule fired on this exact data (13 flags on normal_seed11)."""
    for seed in [11, 31, 32, 33, 34, 35]:
        rows, key = generate_run(seed, normal_only=True)
        assert key["fault_family"] == "none"
        p = HERE / f"_tmp_normal_{seed}.csv"
        try:
            _write_rows(p, rows)
            assert detect_telemetry(p, LIMITS, THRESH) == [], seed
        finally:
            p.unlink(missing_ok=True)


def test_baseline_seeds_do_not_overlap_the_fixture_or_dev_seeds() -> None:
    used = {c[0] for c in DEV_CASES}
    assert not (set(BASELINE_SEEDS) & used)
    assert BASELINE["min_samples_per_phase"] >= 10


def test_decoy_is_never_counted_as_detected() -> None:
    key = {"seed": 1, "fault_family": "benign_mode_change", "true_onset_utc": "2026-11-27T02:00:00Z"}
    flags = [{"timestamp_utc": "2026-11-27T03:00:00Z", "reasons": ["slow_drift:bus_temp_c"], "domain": "spacecraft",
              "rule_origins": {"slow_drift:bus_temp_c": "extended_rule"}}]
    row = score_case("decoy", "dev", "extended", key, flags)
    assert row["detected"] == "n/a (decoy)" and row["false_alarms"] == 1 and row["latency_sec"] == ""
    two = {**row, "case": "decoy", "false_alarms": 2, "false_alarm_reasons": "x"}
    assert any("REQ-A2" in p for p in check_requirements([two]))


def test_requirements_check_fails_on_late_or_missing_detection() -> None:
    late = {"case": "x", "fault_family": "slow_drift", "detected": "yes", "latency_sec": 1200, "false_alarms": 0, "false_alarm_reasons": ""}
    missed = {**late, "detected": "no", "latency_sec": ""}
    assert any("latency" in p for p in check_requirements([late]))
    assert any("missed" in p for p in check_requirements([missed]))
    assert check_requirements([{**late, "latency_sec": 300}]) == []


def test_dev_files_regenerate_from_the_recorded_cases(tmp_path: Path) -> None:
    for seed, fam, onset, normal in DEV_CASES:
        name = DEV_FILE.get(seed, f"dev_seed{seed}.csv")
        write_case(seed, fam, onset, normal, tmp_path / name, tmp_path / "keys")
        got = (tmp_path / name).read_text(encoding="utf-8").splitlines()
        want = (HERE / "sim_data" / name).read_text(encoding="utf-8").splitlines()
        assert got == want, name


def test_positive_corrupted_burst_and_reset_count(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(10)]
    for i in range(2, 6):
        rows[i]["crc_ok"] = 0
        rows[i]["panel_temp_c"] = "NaN"
        rows[i]["rssi_dbm"] = "NaN"
    rows[7]["reset_count"] = 1
    p = tmp_path / "burst_reset.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    reasons = [r for f in flags for r in f["reasons"]]
    assert "corrupted_frame_burst" in reasons
    assert "reset_count_increment" in reasons


def test_positive_ground_link_crc_drop_detected(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(10)]
    rows[5]["crc_ok"] = 0
    rows[5]["rssi_dbm"] = -115.0
    rows[6]["crc_ok"] = 0
    rows[6]["rssi_dbm"] = -114.5
    p = tmp_path / "crc_drop.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    reasons = [r for f in flags for r in f["reasons"]]
    assert "ground_link_crc_drop" in reasons


def test_positive_flatline_and_counter_stall_detected(tmp_path: Path) -> None:
    t0 = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    rows = [_base_row(i, t0) for i in range(10)]
    for i in range(4, 10):
        rows[i]["panel_temp_c"] = 14.25
        rows[i]["uptime_s"] = 1240
    p = tmp_path / "flat.csv"
    _write_rows(p, rows)
    flags = detect_telemetry(p, LIMITS, THRESH)
    reasons = [r for f in flags for r in f["reasons"]]
    assert "flatline:panel_temp_c" in reasons
    assert "counter_stall:uptime_s" in reasons


def test_orbit_period_matches_equatorial_hand_formula() -> None:
    res = analytical_metrics(500.0, 0.0, 10.0)
    a = 6378.137 + 500.0
    mu = 398600.4418
    hand_period_min = (2.0 * math.pi * math.sqrt((a ** 3) / mu)) / 60.0
    assert abs(res["period_min"] - round(hand_period_min, 4)) <= 0.001
    assert abs(res["period_min"] - 94.62) < 0.05

def test_dashboard_status_on_capstone_channels(monkeypatch) -> None:
    import importlib.util
    import json
    from datetime import datetime, timedelta
    import pandas as pd
    import pytest

    repo_root = Path(__file__).resolve().parents[2]
    dash_dir = repo_root / "telemetry-dashboard"
    sim_dir = Path(__file__).resolve().parent / "sim_data"
    limits = json.loads((dash_dir / "limits.json").read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("dash_status", dash_dir / "status.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.get_status("batt_v", 12.0, limits) == "OK"
    assert mod.get_status("batt_v", 11.1, limits) == "MARGINAL"
    assert mod.get_status("batt_v", 10.2, limits) == "OUT_OF_RANGE"
    assert mod.get_status("bus_temp_c", float("nan"), limits) == "NO_DATA"

    now = pd.Timestamp(datetime(2026, 11, 27, 12, 0, 0))
    assert mod.freshness_state(now - timedelta(seconds=600), now)[0] == "STALE"
    assert mod.freshness_state(None, now)[0] == "UNKNOWN"

    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    monkeypatch.setenv("TELEMETRY_EXTRA_DIR", str(sim_dir))
    at = AppTest.from_file(str(dash_dir / "app.py"), default_timeout=30).run()
    box = at.sidebar.selectbox[0]
    sag_matches = [o for o in box.options if o.replace("\\", "/").endswith("/dev_seed106.csv")]
    assert sag_matches
    box.set_value(sag_matches[0]).run()
    assert not at.exception
    assert any("OUT OF RANGE" in e.value for e in at.error)
