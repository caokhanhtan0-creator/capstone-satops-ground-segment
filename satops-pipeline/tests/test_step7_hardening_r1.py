"""Round-1 hardening review: one test per finding. Each of these failed on ss24 (9c846d7)."""
import os, json, shutil, tempfile, subprocess
import numpy as np
import check, plan, store, supervisor, trigger
from shared import atomic_write_json

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_EXAMPLE = os.path.join(HERE, "..", "config", "config.example.json")
ITEM = {"pass_id": "P", "satellite": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000,
        "pipeline_id": "meteor_m2-x_lrpt", "aos_utc": "2026-11-20T00:00:00Z",
        "los_utc": "2026-11-20T00:10:00Z", "max_elevation_deg": 40.0}
FAKE_CAPTURE = "python3 -c \"open('{out_file}','wb').write(b'x'*4096)\""


def _base():
    td = tempfile.mkdtemp()
    os.makedirs(os.path.join(td, "state")); os.makedirs(os.path.join(td, "passes"))
    shutil.copy(CFG_EXAMPLE, os.path.join(td, "config.json"))
    return td


def _catalogue(td):
    p = os.path.join(td, "catalogue.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


# 1. A fake_schedule.json left in state/ must not replace the real plan.
def test_leftover_fake_schedule_is_ignored(monkeypatch):
    td = _base()
    atomic_write_json(os.path.join(td, "state", "fake_schedule.json"),
                      {"passes": [{"pass_id": "H1_REBOOT_PASS", "status": "SCHEDULED"}]})
    monkeypatch.setattr(plan, "fetch_tle", lambda *a, **k: None)  # offline: no TLE, no cache
    plan.run_plan(td, os.path.join(td, "config.json"))
    sched_p = os.path.join(td, "state", "schedule.json")
    sched = json.load(open(sched_p)) if os.path.exists(sched_p) else {"passes": []}
    assert all(p["pass_id"] != "H1_REBOOT_PASS" for p in sched.get("passes", []))


def test_explicit_fake_schedule_is_marked():
    td = _base()
    fake = os.path.join(td, "my_fake.json")
    atomic_write_json(fake, {"passes": [{"pass_id": "T1", "status": "SCHEDULED"}]})
    plan.run_plan(td, os.path.join(td, "config.json"), fake_schedule=fake)
    sched = json.load(open(os.path.join(td, "state", "schedule.json")))
    assert sched["schedule_source"].startswith("fake:")
    assert sched["passes"][0]["schedule_source"] == "fake"


# 2. Clock guard must fail closed when timedatectl cannot be run.
def test_clock_guard_fails_closed(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("timedatectl")
    monkeypatch.setattr(trigger.subprocess, "check_output", boom)
    assert trigger.check_clock_synced() is False


# 3. A broken config.json edited mid-run must not reach the stages.
def test_broken_config_edit_does_not_reach_stages():
    td = _base(); cp = os.path.join(td, "config.json")
    good = supervisor.refresh_active_config(cp, None, td)
    open(cp, "w").write("{broken")
    kept = supervisor.refresh_active_config(cp, good, td)
    assert kept is good
    active = supervisor.active_config_path(td)
    assert json.load(open(active)) == good
    t = supervisor.execute_pass(td, active, dict(ITEM, pass_id="P3"), cap_override=FAKE_CAPTURE,
                                dec_override="true", force_sync=True, fast_dry=True)
    if t: t.join()
    assert json.load(open(os.path.join(td, "passes", "P3", "sidecar.json")))["outcome"] is not None


# 4. An exception in the background decode worker must still give an outcome and a catalogue line.
def test_worker_exception_still_catalogued(monkeypatch):
    td = _base(); cp = os.path.join(td, "config.json")
    def boom(*a, **k):
        raise RuntimeError("simulated decoder crash")
    monkeypatch.setattr(supervisor, "run_decode", boom)
    t = supervisor.execute_pass(td, cp, dict(ITEM, pass_id="P4"), cap_override=FAKE_CAPTURE,
                                force_sync=True, fast_dry=True)
    assert t is not None
    t.join()
    sc = json.load(open(os.path.join(td, "passes", "P4", "sidecar.json")))
    assert sc["outcome"] == "FAILED"
    assert sc["outcome_reasons"][0] == "decode_stage_exception"
    assert [c["pass_id"] for c in _catalogue(td)] == ["P4"]
    assert "simulated decoder crash" in open(os.path.join(td, "logs", "pipeline.log")).read()


# 5. Restart while decode is running: capture was complete, so finish decode instead of FAILED.
def test_restart_during_decode_requeues():
    td = _base()
    pd = os.path.join(td, "passes", "P5"); os.makedirs(pd)
    open(os.path.join(pd, "raw_baseband.cs16"), "wb").write(b"\0" * 4096)
    atomic_write_json(os.path.join(pd, "sidecar.json"), {
        "pass_id": "P5", "raw_iq_bytes": 4096, "capture_abort_reason": None,
        "actual_stop_utc": "2026-11-20T00:11:00Z"})
    atomic_write_json(os.path.join(td, "state", "inflight_P5.json"), {"pass_id": "P5", "pid": 999999})
    requeue = []
    rec = supervisor.recover_orphans(td, requeue=requeue)
    assert rec == [] and requeue == ["P5"]
    assert json.load(open(os.path.join(pd, "sidecar.json"))).get("outcome") is None
    assert os.path.exists(os.path.join(pd, "raw_baseband.cs16"))


def test_restart_during_capture_still_failed():
    td = _base()
    pd = os.path.join(td, "passes", "P6"); os.makedirs(pd)
    open(os.path.join(pd, "raw_baseband_tmp.cs16"), "wb").write(b"\0" * 4096)
    atomic_write_json(os.path.join(pd, "sidecar.json"), {"pass_id": "P6", "triggered_at_utc": "x"})
    atomic_write_json(os.path.join(td, "state", "inflight_P6.json"), {"pass_id": "P6", "pid": 999999})
    requeue = []
    assert supervisor.recover_orphans(td, requeue=requeue) == ["P6"] and requeue == []
    assert not os.path.exists(os.path.join(pd, "raw_baseband_tmp.cs16"))


# 6. decode_complete missing must not count as complete.
def test_missing_decode_complete_is_not_captured():
    td = _base(); cp = os.path.join(td, "config.json")
    pd = os.path.join(td, "passes", "P7", "products"); os.makedirs(pd)
    open(os.path.join(pd, "meteor_m2-x_lrpt.cadu"), "wb").write(b"\0" * (500 * 1024))
    atomic_write_json(os.path.join(td, "passes", "P7", "sidecar.json"), {
        "pass_id": "P7", "planned_duration_s": 10, "sample_rate_hz": 1024000, "raw_iq_bytes": 1024000 * 40})
    check.run_check(td, "P7", cp)
    sc = json.load(open(os.path.join(td, "passes", "P7", "sidecar.json")))
    assert sc["outcome"] == "FAILED" and sc["outcome_reasons"] == ["decoder_incomplete"]


# 7. Catalogue line carries reasons and code version; parallel stores do not duplicate.
def test_catalogue_line_has_reasons_and_no_duplicates():
    import threading
    td = _base()
    pd = os.path.join(td, "passes", "P8"); os.makedirs(pd)
    atomic_write_json(os.path.join(pd, "sidecar.json"), {
        "pass_id": "P8", "outcome": "SKIPPED", "outcome_reasons": ["dongle_unavailable"], "code_version": "abc"})
    ts = [threading.Thread(target=store.run_store, args=(td,)) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    cat = _catalogue(td)
    assert len(cat) == 1
    assert cat[0]["outcome_reasons"] == ["dongle_unavailable"] and cat[0]["code_version"] == "abc"


# 8. Evidence copies of catalogue.jsonl must not be git-ignored.
def test_evidence_catalogue_not_ignored():
    repo = os.path.abspath(os.path.join(HERE, ".."))
    r = subprocess.run(["git", "-C", repo, "check-ignore", "-q", "evidence/unattended_run_1/catalogue.jsonl"])
    assert r.returncode == 1  # 1 = not ignored
    r = subprocess.run(["git", "-C", repo, "check-ignore", "-q", "catalogue.jsonl"])
    assert r.returncode == 0  # live catalogue still ignored


# 9. spectrum_compare finds a signal against a same-file reference and none in noise.
def test_spectrum_compare_signal_vs_noise():
    import spectrum_compare
    fs, rng = 1_024_000, np.random.default_rng(1)
    noise = lambda n: (rng.normal(0, 300, n) + 1j * rng.normal(0, 300, n))
    n = fs * 2
    # 2 s noise, then 2 s noise + a 120 kHz-wide band centred at +2 kHz (about 6 dB above the noise)
    f = np.fft.fftfreq(n, 1 / fs)
    shaped = np.fft.ifft(np.fft.fft(noise(n)) * (np.abs(f - 2000) < 60_000)) * 2.0
    x = np.concatenate([noise(n), noise(n) + shaped])
    iq = np.empty(2 * len(x), dtype=np.int16)
    iq[0::2], iq[1::2] = np.clip(x.real, -32767, 32767), np.clip(x.imag, -32767, 32767)
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "t.cs16"); iq.tofile(p)
        _, excess_sig, _, _ = spectrum_compare.compare(p, 2.5, 0.5, fs)
        _, excess_noise, _, _ = spectrum_compare.compare(p, 1.0, 0.0, fs)
    assert excess_sig > 4.0
    assert abs(excess_noise) < 1.0


# 10. After a restart, a pass that already has a sidecar is not captured a second time.
def test_already_started_pass_not_rerun():
    td = _base()
    pd = os.path.join(td, "passes", "P9"); os.makedirs(pd)
    atomic_write_json(os.path.join(pd, "sidecar.json"), {"pass_id": "P9", "outcome": "FAILED"})
    assert supervisor.already_started(td, "P9") is True
    assert supervisor.already_started(td, "P10") is False


def test_code_on_disk_change_is_detected(monkeypatch):
    # Round 2: the service ran from the development folder; branch checkouts there
    # must be visible in the log and in the next sidecar.
    monkeypatch.setattr(supervisor, "get_code_version", lambda d: "bbbbbbb")
    assert supervisor.code_on_disk_changed("/x", "aaaaaaa") == "bbbbbbb"
    monkeypatch.setattr(supervisor, "get_code_version", lambda d: "aaaaaaa")
    assert supervisor.code_on_disk_changed("/x", "aaaaaaa") is None


def test_dry_run_does_not_leave_fake_guards_behind():
    # Round 2: execute_pass(force_sync=True) used to replace the trigger guards for
    # the rest of the process, so a later real check would always say "synced".
    real = (trigger.check_clock_synced, trigger.check_dongle_present)
    td = tempfile.mkdtemp()
    os.makedirs(os.path.join(td, "state"))
    cfg = os.path.join(td, "config.json")
    atomic_write_json(cfg, {"scheduling": {"pre_aos_margin_s": 0, "post_los_margin_s": 0},
                            "sdr": {"sample_rate_hz": 1024000}, "execution": {}, "storage": {}})
    p = {"pass_id": "P1", "satellite": "S", "norad_id": 1, "frequency_hz": 1, "pipeline_id": "x",
         "aos_utc": "2026-01-01T00:00:00Z", "los_utc": "2026-01-01T00:00:05Z", "max_elevation_deg": 45}
    try:
        supervisor.execute_pass(td, cfg, p, force_sync=True, min_free_gib=10**9)
    except Exception:
        pass
    assert (trigger.check_clock_synced, trigger.check_dongle_present) == real
