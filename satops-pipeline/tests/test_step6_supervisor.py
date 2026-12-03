import os, sys, json, time, fcntl, signal, tempfile, subprocess
from shared import atomic_write_json
from supervisor import recover_orphans

def test_recover_orphaned_inflight():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "state"))
        os.makedirs(os.path.join(td, "passes", "ORPHAN_1"))
        atomic_write_json(os.path.join(td, "state", "inflight_ORPHAN_1.json"), {
            "pass_id": "ORPHAN_1", "pid": 999999, "satellite": "METEOR-M2 3", "aos_utc": "2026-11-19T01:00:00Z"
        })
        rec = recover_orphans(td)
        assert rec == ["ORPHAN_1"]
        sc = json.load(open(os.path.join(td, "passes", "ORPHAN_1", "sidecar.json")))
        assert sc["outcome"] == "FAILED"
        assert sc["trigger_abort_reason"] == "supervisor_restarted_mid_pass"
        assert not os.path.exists(os.path.join(td, "state", "inflight_ORPHAN_1.json"))

def test_sigint_mid_wait_releases_lock():
    with tempfile.TemporaryDirectory() as td:
        cfg_src = os.path.join(os.path.dirname(__file__), "..", "config", "config.example.json")
        cfg_dst = os.path.join(td, "config.json")
        open(cfg_dst, "w").write(open(cfg_src).read())
        sup = os.path.join(os.path.dirname(__file__), "..", "supervisor.py")
        proc = subprocess.Popen([sys.executable, sup, "--base-dir", td, "--config", cfg_dst, "--dry-run"])
        time.sleep(2.5)
        assert proc.poll() is None, "Supervisor exited prematurely!"
        proc.send_signal(signal.SIGINT)
        rc = proc.wait(timeout=10)
        assert rc == 0, f"Unexpected exit code: {rc}"
        lf = open(os.path.join(td, "state", "supervisor.lock"), "a")
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(lf, fcntl.LOCK_UN)
        lf.close()

def test_code_version_and_live_config_reload():
    import os, json, tempfile
    from supervisor import get_code_version, load_config_safe
    from shared import atomic_write_json
    repo_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    ver = get_code_version(repo_dir)
    assert len(ver) >= 7 and ver != "unknown"
    with tempfile.TemporaryDirectory() as td:
        cfg_p = os.path.join(td, "config.json")
        atomic_write_json(cfg_p, {"storage": {"min_free_safety_gib": 10.0}})
        c1 = load_config_safe(cfg_p, {}, td)
        assert c1["storage"]["min_free_safety_gib"] == 10.0
        # Corrupt JSON during manual edit -> keeps previous valid config
        open(cfg_p, "w").write("{broken json")
        c2 = load_config_safe(cfg_p, c1, td)
        assert c2["storage"]["min_free_safety_gib"] == 10.0
        # Valid edit -> reloads dynamically
        atomic_write_json(cfg_p, {"storage": {"min_free_safety_gib": 25.0}})
        c3 = load_config_safe(cfg_p, c2, td)
        assert c3["storage"]["min_free_safety_gib"] == 25.0
