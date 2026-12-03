"""Lessons from unattended-run-1, each with a test that fails on the run-1 code:
  - capture stalls half way (no more data, recorder still alive)  -> capture_stalled, fast
  - aborted capture keeps its real size, is promoted and gets retention (no stale tmp file)
  - the schedule is refreshed while waiting for a pass, not only between passes
  - a pass without an outcome / catalogue line is caught by review_run.
"""
import os, sys, json, shutil, tempfile, threading, time
from datetime import datetime, timezone, timedelta
import capture, supervisor, review_run
from shared import atomic_write_json

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def _cfg(td, **execution):
    ex = {"capture_timeout_margin_s": 30}
    ex.update(execution)
    cfg = {
        "satellites": [{"name": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000,
                        "pipeline_id": "meteor_m2-x_lrpt"}],
        "sdr": {"source": "rtlsdr", "sample_rate_hz": 1024000, "gain_db": 19.7, "baseband_format": "cs16"},
        "execution": ex,
        "storage": {"min_free_safety_gib": 1.0, "keep_failed_iq_hours": 168},
    }
    path = os.path.join(td, "config.json")
    atomic_write_json(path, cfg)
    os.makedirs(os.path.join(td, "passes", "P1"), exist_ok=True)
    os.makedirs(os.path.join(td, "state"), exist_ok=True)
    atomic_write_json(os.path.join(td, "passes", "P1", "sidecar.json"),
                      {"satellite": "METEOR-M2 3", "planned_duration_s": 600})
    return path, os.path.join(td, "passes", "P1", "sidecar.json")


def test_stalled_capture_is_stopped_early_and_keeps_its_data():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _cfg(td, capture_stall_s=2)
        # Writes 1000 bytes, then hangs while still alive (what run 1 looked like).
        cmd = f"{PY} -c \"import time; open('{{out_file}}','wb').write(b'x'*1000); time.sleep(120)\""
        t0 = time.time()
        ok = capture.run_capture(td, "P1", cfg, duration_s=600, cmd_override=cmd, poll_s=0.2)
        assert time.time() - t0 < 20, "a stalled recorder must be stopped long before the pass ends"
        assert ok is False
        d = json.load(open(sc))
        assert d["capture_abort_reason"] == "capture_stalled"
        assert d["outcome"] == "FAILED" and d["outcome_reasons"] == ["capture_stalled"]
        assert d["raw_iq_bytes"] == 1000, "the sidecar must record the real size, not 0"
        assert d["raw_iq_partial"] is True and d["raw_iq_kept"] is True
        assert d["raw_iq_delete_after_utc"]
        pdir = os.path.join(td, "passes", "P1")
        assert os.path.exists(os.path.join(pdir, "raw_baseband.cs16"))
        assert not [f for f in os.listdir(pdir) if f.startswith("raw_baseband_tmp")]


def test_timeout_with_growing_file_is_promoted_not_left_as_tmp():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _cfg(td, capture_stall_s=60)
        cmd = f"{PY} -c \"import time; f=open('{{out_file}}','wb'); [ (f.write(b'y'*100), f.flush(), time.sleep(0.1)) for i in range(600) ]\""
        ok = capture.run_capture(td, "P1", cfg, duration_s=600, cmd_override=cmd, timeout_override=3, poll_s=0.2)
        assert ok is False
        d = json.load(open(sc))
        assert d["capture_abort_reason"] == "capture_timeout"
        assert d["raw_iq_bytes"] > 0
        assert d["raw_iq_bytes"] == os.path.getsize(os.path.join(td, "passes", "P1", "raw_baseband.cs16"))
        assert not os.path.exists(os.path.join(td, "passes", "P1", "raw_baseband_tmp.cs16"))


def test_normal_capture_is_unchanged():
    with tempfile.TemporaryDirectory() as td:
        cfg, sc = _cfg(td, capture_stall_s=5)
        cmd = f"{PY} -c \"open('{{out_file}}','wb').write(b'z'*500)\""
        assert capture.run_capture(td, "P1", cfg, duration_s=600, cmd_override=cmd, poll_s=0.2) is True
        d = json.load(open(sc))
        assert d["capture_abort_reason"] is None and d["raw_iq_bytes"] == 500
        assert "raw_iq_partial" not in d and "outcome" not in d


def test_refresh_due_rules():
    due = supervisor.refresh_due
    assert due(0, 21600, 21601, 3600) is True
    assert due(0, 21600, 100, 3600) is False          # not old enough
    assert due(0, 21600, 21601, 60) is False           # too close to the next pass: never plan into a pass
    assert due(0, 21600, 21601, 121) is True


def test_schedule_is_refreshed_while_waiting_for_a_pass(monkeypatch):
    with tempfile.TemporaryDirectory() as td:
        cfg_src = json.load(open(os.path.join(HERE, "..", "config", "config.example.json")))
        cfg_src["scheduling"]["refresh_interval_hours"] = 2.0 / 3600   # 2 s
        cfg_path = os.path.join(td, "config.json")
        atomic_write_json(cfg_path, cfg_src)
        calls = []

        def fake_plan(base_dir, config_path, is_dry_run=False, fake_schedule=None):
            calls.append(time.time())
            aos = datetime.now(timezone.utc) + timedelta(hours=1)
            atomic_write_json(os.path.join(base_dir, "state", "schedule.json"), {"passes": [{
                "pass_id": "WAIT_1", "satellite": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000,
                "pipeline_id": "meteor_m2-x_lrpt", "status": "SCHEDULED", "max_elevation_deg": 45.0,
                "aos_utc": aos.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "los_utc": (aos + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")}]})

        monkeypatch.setattr(supervisor, "run_plan", fake_plan)
        stopper = threading.Timer(8.0, lambda: setattr(supervisor, "STOP_REQUESTED", True))
        stopper.start()
        try:
            supervisor.run_supervisor(td, cfg_path)
        finally:
            stopper.cancel()
        # One plan at start, then one about every 2 s while the pass is an hour away.
        assert len(calls) >= 3, f"schedule was refreshed {len(calls)} time(s) in 8 s while waiting"
        arch = os.listdir(os.path.join(td, "logs", "schedules"))
        assert len(arch) >= 3


def test_archive_schedule_keeps_only_the_newest():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "state"))
        atomic_write_json(os.path.join(td, "state", "schedule.json"), {"passes": []})
        d = os.path.join(td, "logs", "schedules")
        os.makedirs(d)
        for i in range(25):
            open(os.path.join(d, f"schedule_2026010{i % 10}T0000{i:02d}Z.json"), "w").write("{}")
        supervisor.archive_schedule(td, keep=5)
        assert len(os.listdir(d)) == 5


def test_review_run_flags_pass_with_no_outcome_and_no_catalogue_line():
    td = tempfile.mkdtemp()
    os.makedirs(os.path.join(td, "state"))
    pdir = os.path.join(td, "passes", "GHOST")
    os.makedirs(pdir)
    atomic_write_json(os.path.join(pdir, "sidecar.json"), {
        "pass_id": "GHOST", "satellite": "METEOR-M2 3", "aos_utc": "2026-11-20T02:00:00Z", "raw_iq_bytes": 532336640})
    open(os.path.join(td, "catalogue.jsonl"), "w").write("")
    _, results = review_run.review(td, start=review_run.parse_utc("2026-11-19T17:00:00Z"), end=review_run.parse_utc("2026-11-21T17:00:00Z"))
    status = {n: (s, d) for n, s, d in results}
    assert status["One outcome"][0] == "FAIL"
    assert "GHOST" in status["One outcome"][1]
    shutil.rmtree(td)
