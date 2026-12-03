import os, json, time, shlex, fcntl, argparse, subprocess
from datetime import datetime, timezone, timedelta
from shared import update_sidecar

def _file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0

def _stop_process(proc):
    proc.terminate()
    try: proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait()

def watch_process(proc, hard_timeout_s, stall_s, size_fn, poll_s=1.0):
    """Wait for proc to finish. Returns None (finished by itself), "capture_timeout"
    (ran past the hard deadline) or "capture_stalled" (the recording file stopped
    growing for stall_s seconds while the process kept running). The stall check is the
    run-1 lesson: a recorder that hangs half way keeps its USB handle and produces
    nothing for the rest of the pass, and a plain timeout only notices after the pass is over."""
    start = time.monotonic()
    last_size, last_growth = size_fn(), start
    while True:
        if proc.poll() is not None:
            return None
        now = time.monotonic()
        if now - start >= hard_timeout_s:
            return "capture_timeout"
        size = size_fn()
        if size > last_size:
            last_size, last_growth = size, now
        if stall_s and now - last_growth >= stall_s:
            return "capture_stalled"
        time.sleep(poll_s)

def run_capture(base_dir, pass_id, config_path, duration_s=None,
                cmd_override=None, timeout_override=None, poll_s=1.0):
    cfg = json.load(open(config_path))
    pass_dir = os.path.join(base_dir, "passes", pass_id)
    sidecar_path = os.path.join(pass_dir, "sidecar.json")
    lock_path = os.path.join(pass_dir, ".sidecar.lock")
    sidecar = json.load(open(sidecar_path))
    if sidecar.get("trigger_abort_reason"):
        return False
    sdr = cfg["sdr"]
    freq_hz = sidecar.get("frequency_hz", cfg["satellites"][0]["frequency_hz"])
    dur = int(duration_s if duration_s is not None else sidecar.get("planned_duration_s", 30))
    tmp_prefix = os.path.join(pass_dir, "raw_baseband_tmp")
    tmp_file = tmp_prefix + "." + sdr["baseband_format"]
    final_file = os.path.join(pass_dir, "raw_baseband." + sdr["baseband_format"])
    log_path = os.path.join(pass_dir, "capture.log")
    if cmd_override:
        cmd = shlex.split(cmd_override.replace("{out_file}", tmp_file))
    else:
        cmd = ["satdump", "record", tmp_prefix, "--source", sdr["source"],
               "--samplerate", str(sdr["sample_rate_hz"]), "--frequency", str(freq_hz),
               "--gain", str(sdr["gain_db"]), "--baseband_format", sdr["baseband_format"],
               "--timeout", str(dur)]
    hard_timeout = timeout_override or (dur + cfg.get("execution", {}).get("capture_timeout_margin_s", 30))
    sdr_lock = os.path.join(base_dir, "state", "sdr.lock")
    os.makedirs(os.path.dirname(sdr_lock), exist_ok=True)
    abort_reason = None
    lf = open(sdr_lock, "a")
    try:
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lf.close()
        update_sidecar(sidecar_path, lock_path, {"capture_abort_reason": "dongle_unavailable", "outcome": "FAILED", "outcome_reasons": ["dongle_unavailable"]})
        return False
    try:
        started_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        stall_s = cfg.get("execution", {}).get("capture_stall_s", 60)
        with open(log_path, "w") as log_f:
            proc = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT)
            abort_reason = watch_process(proc, hard_timeout, stall_s, lambda: _file_size(tmp_file), poll_s)
            if abort_reason:
                _stop_process(proc)
            elif proc.returncode != 0:
                abort_reason = "capture_runtime_error"
        stopped_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    finally:
        fcntl.flock(lf, fcntl.LOCK_UN)
        lf.close()
    iq_bytes = 0
    partial = False
    if abort_reason is None:
        if os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 0:
            os.replace(tmp_file, final_file)
            iq_bytes = os.path.getsize(final_file)
        elif os.path.exists(final_file) and os.path.getsize(final_file) > 0:
            iq_bytes = os.path.getsize(final_file)
        else:
            abort_reason = "capture_incomplete"
    elif os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 0:
        # Aborted capture with data on disk (run 1: 2.1 GB left as raw_baseband_tmp.cs16 while
        # the sidecar said raw_iq_bytes 0). Keep the real size, promote the file as the design
        # says, and put it under the retention rules so store.py can delete it later.
        os.replace(tmp_file, final_file)
        iq_bytes = os.path.getsize(final_file)
        partial = True
    updates = {
        "capture_command": " ".join(cmd), "actual_start_utc": started_utc,
        "actual_stop_utc": stopped_utc, "sample_rate_hz": sdr["sample_rate_hz"],
        "baseband_format": sdr["baseband_format"], "raw_iq_bytes": iq_bytes,
        "capture_abort_reason": abort_reason,
    }
    if partial:
        keep_h = cfg.get("storage", {}).get("keep_failed_iq_hours", 168)
        delete_after = datetime.now(timezone.utc) + timedelta(hours=keep_h)
        updates["raw_iq_partial"] = True
        updates["raw_iq_kept"] = True
        updates["raw_iq_delete_after_utc"] = delete_after.strftime("%Y-%m-%dT%H:%M:%SZ")
    if abort_reason:
        updates["outcome"] = "FAILED"
        updates["outcome_reasons"] = [abort_reason]
    update_sidecar(sidecar_path, lock_path, updates)
    return abort_reason is None

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--pass-id", required=True)
    p.add_argument("--config", default="config/config.json")
    p.add_argument("--duration-s", type=int, default=None)
    p.add_argument("--capture-cmd-override", default=None)
    p.add_argument("--timeout-override", type=int, default=None)
    a = p.parse_args()
    ok = run_capture(a.base_dir, a.pass_id, a.config, a.duration_s, a.capture_cmd_override, a.timeout_override)
    raise SystemExit(0 if ok else 1)
