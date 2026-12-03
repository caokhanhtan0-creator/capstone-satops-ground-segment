"""Session 23 review, round 1: one regression test per code finding."""
import os, json, tempfile
import trigger, supervisor
from shared import atomic_write_json
from capture import run_capture

CFG = {
    "satellites": [{"name": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000, "pipeline_id": "meteor_m2-x_lrpt"}],
    "sdr": {"source": "rtlsdr", "sample_rate_hz": 1024000, "gain_db": 35, "baseband_format": "cs16"},
    "execution": {"capture_timeout_margin_s": 5},
}


def _init(td):
    os.makedirs(os.path.join(td, "passes", "P1"))
    os.makedirs(os.path.join(td, "state"))
    cfg = os.path.join(td, "config.json")
    atomic_write_json(cfg, CFG)
    atomic_write_json(os.path.join(td, "passes", "P1", "sidecar.json"), {"satellite": "METEOR-M2 3"})
    return cfg, os.path.join(td, "passes", "P1", "sidecar.json")


def test_clock_guard_fails_closed(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("timedatectl")
    monkeypatch.setattr(trigger.subprocess, "check_output", boom)
    assert trigger.check_clock_synced() is False


def test_capture_nonzero_exit_uses_vocabulary_code():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        assert run_capture(td, "P1", cfg, cmd_override="false", timeout_override=5) is False
        assert json.load(open(sc))["capture_abort_reason"] == "capture_runtime_error"


def test_capture_empty_file_uses_vocabulary_code():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _init(td)
        assert run_capture(td, "P1", cfg, cmd_override="true", timeout_override=5) is False
        assert json.load(open(sc))["capture_abort_reason"] == "capture_incomplete"


def test_already_started_pass_is_not_rerun():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "passes", "P9"))
        atomic_write_json(os.path.join(td, "passes", "P9", "sidecar.json"), {"pass_id": "P9"})
        assert supervisor.already_started(td, "P9") is True
        assert supervisor.already_started(td, "P10") is False
