import os, re, json, shlex, argparse, subprocess
from datetime import datetime, timezone
from shared import update_sidecar, locked_file, atomic_write_json

# SatDump 1.2.2 loads ./settings.json (current folder) before ~/.config/satdump/settings.json,
# and at start-up it re-downloads TLEs from celestrak when its update interval has passed
# (default 1 day, up to 10 tries, no network timeout set). An offline decode does not need
# TLEs, so the pipeline runs SatDump from its own folder with auto-update set to "Never".
SATDUMP_CLI_SETTINGS = {"satdump_general": {"tle_update_interval": {"value": "Never"}}}

def satdump_cli_dir(base_dir):
    d = os.path.abspath(os.path.join(base_dir, "state", "satdump_cli"))
    os.makedirs(d, exist_ok=True)
    atomic_write_json(os.path.join(d, "settings.json"), SATDUMP_CLI_SETTINGS)
    return d

def parse_satdump_version(log_path):
    if not os.path.exists(log_path):
        return None
    with open(log_path, "r", errors="replace") as f:
        for line in f:
            m = re.search(r"Starting (SatDump v[\d.]+)", line)
            if m:
                return m.group(1)
    return None

def parse_decode_coverage(log_path, is_override=False, abort_reason=None):
    if is_override:
        return (100.0 if abort_reason is None else None), (abort_reason is None)
    last_pct, demod_finished = None, False
    if os.path.exists(log_path):
        with open(log_path, "r", errors="replace") as f:
            for line in f:
                m = re.search(r"Progress\s+(\d+(?:\.\d+)?)%", line)
                if m:
                    last_pct = float(m.group(1))
                if "Demodulation finished" in line:
                    demod_finished = True
    return last_pct, (abort_reason is None and demod_finished)

def run_decode(base_dir, pass_id, config_path, cmd_override=None, timeout_override=None):
    pass_dir = os.path.join(base_dir, "passes", pass_id)
    sidecar_path = os.path.join(pass_dir, "sidecar.json")
    lock_path = os.path.join(pass_dir, ".sidecar.lock")
    iq_path = os.path.abspath(os.path.join(pass_dir, "raw_baseband.cs16"))
    out_dir = os.path.abspath(os.path.join(pass_dir, "products"))
    log_path = os.path.join(pass_dir, "decode.log")
    with open(config_path) as f: cfg = json.load(f)
    with open(sidecar_path) as f: sidecar = json.load(f)
    if sidecar.get("trigger_abort_reason") or sidecar.get("capture_abort_reason"):
        return
    if not os.path.exists(iq_path) or os.path.getsize(iq_path) == 0:
        update_sidecar(sidecar_path, lock_path, {"decode_abort_reason": "decoder_error", "decode_complete": False})
        return
    os.makedirs(out_dir, exist_ok=True)
    run_cwd = None
    if cmd_override:
        cmd = shlex.split(cmd_override)
    else:
        sat_cfg = next((s for s in cfg.get("satellites", []) if s["name"] == sidecar.get("satellite")), None)
        if not sat_cfg:
            update_sidecar(sidecar_path, lock_path, {"decode_abort_reason": "decoder_error", "decode_complete": False})
            return
        cmd = ["satdump", sat_cfg["pipeline_id"], "baseband", iq_path, out_dir,
               "--samplerate", str(sidecar.get("sample_rate_hz", 1024000)),
               "--baseband_format", sidecar.get("baseband_format", "cs16")]
        run_cwd = satdump_cli_dir(base_dir)
    timeout_s = timeout_override or cfg.get("execution", {}).get("decode_timeout_s", 300)
    abort_reason = None
    with locked_file(os.path.join(base_dir, "state", "decode.lock")):
        started_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(log_path, "w") as log_f:
            proc = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT, cwd=run_cwd)
            try:
                proc.wait(timeout=timeout_s)
                if proc.returncode != 0:
                    abort_reason = "decoder_error"
            except subprocess.TimeoutExpired:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
                abort_reason = "decoder_error"
        ended_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if abort_reason is None and not os.listdir(out_dir):
        abort_reason = "decoder_error"
    last_pct, dec_complete = parse_decode_coverage(log_path, is_override=bool(cmd_override), abort_reason=abort_reason)
    update_sidecar(sidecar_path, lock_path, {
        "decode_command": " ".join(cmd), "tool_version": parse_satdump_version(log_path),
        "decode_started_utc": started_utc, "decode_ended_utc": ended_utc,
        "decode_abort_reason": abort_reason,
        "decode_progress_pct": last_pct, "decode_complete": dec_complete,
        "decode_cwd": run_cwd,
    })

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--pass-id", required=True)
    p.add_argument("--config", default="config/config.json")
    p.add_argument("--decode-cmd-override", default=None)
    p.add_argument("--timeout-override", type=int, default=None)
    a = p.parse_args()
    run_decode(a.base_dir, a.pass_id, a.config, a.decode_cmd_override, a.timeout_override)
