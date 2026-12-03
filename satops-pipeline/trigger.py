import os, json, fcntl, shutil, argparse, subprocess
from datetime import datetime, timezone
from shared import update_sidecar

def check_clock_synced():
    try:
        out = subprocess.check_output(
            ["timedatectl", "show", "-p", "NTP", "-p", "NTPSynchronized"],
            stderr=subprocess.DEVNULL, text=True, timeout=5
        )
        props = dict(line.split("=", 1) for line in out.strip().splitlines() if "=" in line)
        return props.get("NTP", "").lower() == "yes" and props.get("NTPSynchronized", "").lower() == "yes"
    except Exception:
        # Fail closed: if we cannot read the clock state we cannot claim it is synchronised.
        return False

def check_dongle_present():
    try:
        out = subprocess.check_output(["lsusb"], stderr=subprocess.DEVNULL, text=True, timeout=5)
        return ("0bda:2838" in out.lower()) or ("0bda:2832" in out.lower()) or ("rtl283" in out.lower())
    except Exception:
        return False

def run_trigger(base_dir, pass_id, config_path, min_free_gib=None,
                force_clock_unsynced=False, force_no_dongle=False):
    cfg = json.load(open(config_path))
    pass_dir = os.path.join(base_dir, "passes", pass_id)
    os.makedirs(pass_dir, exist_ok=True)
    sidecar_path = os.path.join(pass_dir, "sidecar.json")
    lock_path = os.path.join(pass_dir, ".sidecar.lock")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    abort_reason = None
    if force_clock_unsynced or not check_clock_synced():
        abort_reason = "host_clock_unsynced"
    else:
        req_gib = min_free_gib if min_free_gib is not None else cfg["storage"]["min_free_safety_gib"]
        free_gib = shutil.disk_usage(base_dir).free / (1024 ** 3)
        if free_gib < req_gib:
            abort_reason = "insufficient_disk_space"
        elif force_no_dongle or not check_dongle_present():
            abort_reason = "dongle_unavailable"
        else:
            sdr_lock = os.path.join(base_dir, "state", "sdr.lock")
            os.makedirs(os.path.dirname(sdr_lock), exist_ok=True)
            lf = open(sdr_lock, "a")
            try:
                fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(lf, fcntl.LOCK_UN)
            except BlockingIOError:
                abort_reason = "dongle_unavailable"
            finally:
                lf.close()
    updates = {"triggered_at_utc": now_str, "trigger_abort_reason": abort_reason}
    if abort_reason:
        updates["outcome"] = "SKIPPED"
        updates["outcome_reasons"] = [abort_reason]
    update_sidecar(sidecar_path, lock_path, updates)
    return abort_reason is None

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--pass-id", required=True)
    p.add_argument("--config", default="config/config.json")
    p.add_argument("--min-free-gib", type=float, default=None)
    p.add_argument("--force-clock-unsynced", action="store_true")
    p.add_argument("--force-no-dongle", action="store_true")
    a = p.parse_args()
    ok = run_trigger(a.base_dir, a.pass_id, a.config, a.min_free_gib, a.force_clock_unsynced, a.force_no_dongle)
    raise SystemExit(0 if ok else 2)
