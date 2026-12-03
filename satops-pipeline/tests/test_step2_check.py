from check import classify_pass

def test_early_aborts_never_promoted():
    # SKIPPED
    assert classify_pass("dongle_unavailable", None, None, 1000, 100) == ("SKIPPED", "dongle_unavailable")
    assert classify_pass("insufficient_disk_space", None, None, 1000, 100) == ("SKIPPED", "insufficient_disk_space")
    assert classify_pass("host_clock_unsynced", None, None, 1000, 100) == ("SKIPPED", "host_clock_unsynced")
    
    # FAILED trigger
    assert classify_pass("supervisor_restarted_mid_pass", None, None, 1000, 100) == ("FAILED", "supervisor_restarted_mid_pass")
    
    # FAILED capture
    assert classify_pass(None, "capture_timeout", None, 1000, 100) == ("FAILED", "capture_timeout")
    
    # FAILED decode
    assert classify_pass(None, None, "decoder_error", 1000, 100) == ("FAILED", "decoder_error")

def test_frame_metrics():
    # 0 frames -> Noise/No signal
    assert classify_pass(None, None, None, 0, 100) == ("FAILED", "no_signal_lock_or_flat_image")
    # Low frames -> Below minimum placeholder
    assert classify_pass(None, None, None, 50, 100) == ("FAILED", "no_signal_lock_or_flat_image")
    # Good decode
    assert classify_pass(None, None, None, 250, 100) == ("CAPTURED", None)

def test_cadu_file_frame_count():
    import os, tempfile
    from check import get_metrics
    with tempfile.TemporaryDirectory() as td:
        prod = os.path.join(td, "products")
        os.makedirs(prod)
        # 0-byte CADU (noise fixture matching SatDump 120s noise output)
        open(os.path.join(prod, "meteor_m2-x_lrpt.cadu"), "wb").write(b"")
        assert get_metrics(td)["cadu_frames_decoded"] == 0
        # 150 valid CADU frames (150 * 1024 bytes)
        open(os.path.join(prod, "meteor_m2-x_lrpt.cadu"), "wb").write(b"\x00" * (150 * 1024))
        assert get_metrics(td)["cadu_frames_decoded"] == 150

def test_sample_completeness_degraded_and_decoder_incomplete():
    import os, json, tempfile
    from check import run_check
    from shared import atomic_write_json
    with tempfile.TemporaryDirectory() as td:
        cfg = os.path.join(td, "config.json")
        atomic_write_json(cfg, {
            "sdr": {"sample_rate_hz": 1024000},
            "quality": {"min_cadu_frames": 10, "min_sample_completeness_ratio": 0.95},
            "storage": {"keep_captured_iq_hours": 48, "keep_failed_iq_hours": 168},
        })
        # Case A: Good frames (50) but truncated IQ (80% < 95%) -> DEGRADED
        p1 = os.path.join(td, "passes", "P_DEG", "products")
        os.makedirs(p1)
        open(os.path.join(p1, "meteor_m2-x_lrpt.cadu"), "wb").write(b"\x00" * (50 * 1024))
        atomic_write_json(os.path.join(td, "passes", "P_DEG", "sidecar.json"), {
            "pass_id": "P_DEG", "planned_duration_s": 100, "sample_rate_hz": 1024000,
            "raw_iq_bytes": int(1024000 * 4 * 80), "decode_complete": True,
        })
        run_check(td, "P_DEG", cfg)
        sc1 = json.load(open(os.path.join(td, "passes", "P_DEG", "sidecar.json")))
        assert sc1["outcome"] == "DEGRADED"
        assert "incomplete_iq_capture" in sc1["outcome_reasons"]
        assert sc1["checks"]["sample_completeness_ratio"] == 0.8

        # Case B: Decoder did not finish -> FAILED (decoder_incomplete)
        p2 = os.path.join(td, "passes", "P_INC", "products")
        os.makedirs(p2)
        open(os.path.join(p2, "meteor_m2-x_lrpt.cadu"), "wb").write(b"\x00" * (50 * 1024))
        atomic_write_json(os.path.join(td, "passes", "P_INC", "sidecar.json"), {
            "pass_id": "P_INC", "planned_duration_s": 100, "sample_rate_hz": 1024000,
            "raw_iq_bytes": int(1024000 * 4 * 100), "decode_complete": False,
        })
        run_check(td, "P_INC", cfg)
        sc2 = json.load(open(os.path.join(td, "passes", "P_INC", "sidecar.json")))
        assert sc2["outcome"] == "FAILED"
        assert sc2["outcome_reasons"] == ["decoder_incomplete"]
