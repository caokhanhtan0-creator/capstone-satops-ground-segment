import os, json, fcntl, tempfile
import trigger
from shared import atomic_write_json
from trigger import run_trigger
from capture import run_capture

CFG = {
    "satellites": [{"name": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000, "pipeline_id": "meteor_m2-x_lrpt"}],
    "sdr": {"source": "rtlsdr", "sample_rate_hz": 1024000, "gain_db": 35, "baseband_format": "cs16"},
    "execution": {"capture_timeout_margin_s": 5},
    "storage": {"min_free_safety_gib": 1.0},
}

def _init(td):
    os.makedirs(os.path.join(td, "passes", "P1"), exist_ok=True)
    os.makedirs(os.path.join(td, "state"), exist_ok=True)
    cfg = os.path.join(td, "config.json")
    atomic_write_json(cfg, CFG)
    atomic_write_json(os.path.join(td, "passes", "P1", "sidecar.json"), {"satellite": "METEOR-M2 3"})
    return cfg, os.path.join(td, "passes", "P1", "sidecar.json")

def test_trigger_clock_unsynced():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        assert run_trigger(td, "P1", cfg, min_free_gib=0.0, force_clock_unsynced=True) is False
        data = json.load(open(sc))
        assert data["outcome"] == "SKIPPED"
        assert data["trigger_abort_reason"] == "host_clock_unsynced"

def test_trigger_dongle_unavailable(monkeypatch):
    monkeypatch.setattr(trigger, "check_clock_synced", lambda: True)
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        assert run_trigger(td, "P1", cfg, min_free_gib=0.0, force_no_dongle=True) is False
        data = json.load(open(sc))
        assert data["outcome"] == "SKIPPED"
        assert data["trigger_abort_reason"] == "dongle_unavailable"

def test_trigger_insufficient_disk_space(monkeypatch):
    monkeypatch.setattr(trigger, "check_clock_synced", lambda: True)
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        assert run_trigger(td, "P1", cfg, min_free_gib=999999.0) is False
        data = json.load(open(sc))
        assert data["outcome"] == "SKIPPED"
        assert data["trigger_abort_reason"] == "insufficient_disk_space"

def test_capture_timeout_releases_lock():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        ok = run_capture(td, "P1", cfg, cmd_override="sleep 60", timeout_override=2)
        assert ok is False
        data = json.load(open(sc))
        assert data["outcome"] == "FAILED"
        assert data["capture_abort_reason"] == "capture_timeout"
        lf = open(os.path.join(td, "state", "sdr.lock"), "a")
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(lf, fcntl.LOCK_UN)
        lf.close()

def test_check_clock_synced_requires_both_ntp_and_synchronized(monkeypatch):
    import subprocess
    from trigger import check_clock_synced
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: "NTP=no\nNTPSynchronized=yes\n")
    assert check_clock_synced() is False
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: "NTP=yes\nNTPSynchronized=yes\n")
    assert check_clock_synced() is True
