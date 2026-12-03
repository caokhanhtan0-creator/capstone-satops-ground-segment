"""Session 23 review round 3: an offline SatDump decode must not start a TLE download."""
import os, json, tempfile
import decode
from shared import atomic_write_json


class FakePopen:
    """Stands in for SatDump: records how it was started and writes one product file."""
    calls = []

    def __init__(self, cmd, stdout=None, stderr=None, cwd=None):
        FakePopen.calls.append({"cmd": cmd, "cwd": cwd})
        self.returncode = 0
        if cmd and cmd[0] == "satdump":
            out_dir = cmd[4]
            open(os.path.join(out_dir, "meteor_m2-x_lrpt.cadu"), "wb").write(b"")

    def wait(self, timeout=None):
        return 0


def _setup(td):
    pdir = os.path.join(td, "passes", "P1")
    os.makedirs(pdir)
    cfg = os.path.join(td, "config.json")
    atomic_write_json(cfg, {
        "satellites": [{"name": "METEOR-M2 3", "pipeline_id": "meteor_m2-x_lrpt"}],
        "execution": {"decode_timeout_s": 5},
    })
    atomic_write_json(os.path.join(pdir, "sidecar.json"), {"satellite": "METEOR-M2 3"})
    open(os.path.join(pdir, "raw_baseband.cs16"), "wb").write(b"1234")
    return pdir, cfg


def test_real_decode_runs_satdump_with_tle_update_off(monkeypatch):
    FakePopen.calls = []
    monkeypatch.setattr(decode.subprocess, "Popen", FakePopen)
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td)
        os.chdir(td)  # base_dir "." as in the service
        try:
            decode.run_decode(".", "P1", cfg)
        finally:
            os.chdir(old)
        call = FakePopen.calls[-1]
        expected_cwd = os.path.realpath(os.path.join(td, "state", "satdump_cli"))
        assert os.path.realpath(call["cwd"]) == expected_cwd
        settings = json.load(open(os.path.join(expected_cwd, "settings.json")))
        assert settings["satdump_general"]["tle_update_interval"]["value"] == "Never"
        # SatDump starts in another folder, so file paths in the command must be absolute
        assert os.path.isabs(call["cmd"][3]) and os.path.isabs(call["cmd"][4])
        sc = json.load(open(os.path.join(pdir, "sidecar.json")))
        assert sc["decode_abort_reason"] is None
        assert os.path.realpath(sc["decode_cwd"]) == expected_cwd


def test_override_command_keeps_callers_folder(monkeypatch):
    FakePopen.calls = []
    monkeypatch.setattr(decode.subprocess, "Popen", FakePopen)
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td)
        os.makedirs(os.path.join(pdir, "products"))
        open(os.path.join(pdir, "products", "x"), "w").write("x")
        decode.run_decode(td, "P1", cfg, cmd_override="true")
        assert FakePopen.calls[-1]["cwd"] is None
