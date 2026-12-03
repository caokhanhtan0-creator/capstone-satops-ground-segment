import os, tempfile, json
from shared import atomic_write_json, update_sidecar, append_catalogue
from store import run_store

def test_atomic_half_written():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "test.json")
        atomic_write_json(path, {"key": "value"})
        assert os.path.exists(path)
        with open(path) as f:
            assert json.load(f)["key"] == "value"
        assert not os.path.exists(path + ".tmp")

def test_idempotent_catalogue_and_prune():
    with tempfile.TemporaryDirectory() as td:
        pass_dir = os.path.join(td, "passes", "TEST-PASS")
        os.makedirs(os.path.join(td, "state"))
        os.makedirs(pass_dir)
        
        sidecar_path = os.path.join(pass_dir, "sidecar.json")
        iq_path = os.path.join(pass_dir, "raw_baseband.cs16")
        with open(iq_path, "wb") as f: f.write(b"0" * 1024)
        
        # Init sidecar (past delete time, not catalogued)
        update_sidecar(sidecar_path, os.path.join(pass_dir, ".sidecar.lock"), {
            "satellite": "METEOR-M2 3",
            "aos_utc": "2026-11-18T10:00:00Z",
            "outcome": "CAPTURED",
            "raw_iq_kept": True,
            "raw_iq_delete_after_utc": "2026-11-20T10:00:00Z",
            "stored_at_utc": None
        })
        
        # Run store before prune time
        run_store(td, now_utc_iso="2026-11-19T10:00:00Z")
        assert os.path.exists(iq_path) # Retained
        with open(os.path.join(td, "catalogue.jsonl")) as f:
            lines = f.read().splitlines()
            assert len(lines) == 1 # Catalogued
            assert "CAPTURED" in lines[0]
            
        with open(sidecar_path) as f:
            assert json.load(f)["stored_at_utc"] is not None
            
        # Run store again after prune time
        run_store(td, now_utc_iso="2026-11-21T10:00:00Z")
        assert not os.path.exists(iq_path) # Pruned
        
        with open(os.path.join(td, "catalogue.jsonl")) as f:
            lines = f.read().splitlines()
            assert len(lines) == 1 # Idempotent, no duplicate catalogue entries

def test_rotating_log_and_ansi_strip():
    import os, tempfile
    from shared import write_pipeline_log
    with tempfile.TemporaryDirectory() as td:
        for i in range(25):
            write_pipeline_log(td, f"\x1b[32m[2026-11-19T00:00:00Z] [PLAN] line {i}\x1b[0m", max_bytes=400, backup_count=2)
        log_f = os.path.join(td, "logs", "pipeline.log")
        assert os.path.exists(log_f)
        assert os.path.exists(log_f + ".1")
        content = open(log_f).read()
        assert "\x1b[" not in content
