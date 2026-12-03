import os, json, tempfile
from decode import run_decode
from shared import atomic_write_json

def _setup(td, sidecar, with_iq=True):
    pdir = os.path.join(td, "passes", "P1")
    os.makedirs(pdir)
    cfg = os.path.join(td, "config.json")
    atomic_write_json(cfg, {"satellites": [], "execution": {"decode_timeout_s": 5}})
    atomic_write_json(os.path.join(pdir, "sidecar.json"), sidecar)
    if with_iq:
        open(os.path.join(pdir, "raw_baseband.cs16"), "wb").write(b"1234")
    return pdir, cfg

def test_decode_skip_on_prior_abort():
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td, {"capture_abort_reason": "capture_timeout"})
        run_decode(td, "P1", cfg)
        assert json.load(open(os.path.join(pdir, "sidecar.json"))).get("decode_started_utc") is None

def test_decode_missing_iq():
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td, {}, with_iq=False)
        run_decode(td, "P1", cfg)
        assert json.load(open(os.path.join(pdir, "sidecar.json")))["decode_abort_reason"] == "decoder_error"

def test_decode_timeout():
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td, {})
        run_decode(td, "P1", cfg, cmd_override="sleep 10", timeout_override=1)
        assert json.load(open(os.path.join(pdir, "sidecar.json")))["decode_abort_reason"] == "decoder_error"

def test_decode_exit_nonzero():
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td, {})
        run_decode(td, "P1", cfg, cmd_override="python3.11 -c 'import sys; sys.exit(1)'")
        assert json.load(open(os.path.join(pdir, "sidecar.json")))["decode_abort_reason"] == "decoder_error"

def test_decode_exit_zero_writes_nothing():
    with tempfile.TemporaryDirectory() as td:
        pdir, cfg = _setup(td, {})
        run_decode(td, "P1", cfg, cmd_override="python3.11 -c 'print(\"Starting SatDump v1.2.2\")'")
        sc = json.load(open(os.path.join(pdir, "sidecar.json")))
        assert sc["decode_abort_reason"] == "decoder_error"
        assert sc["tool_version"] == "SatDump v1.2.2"