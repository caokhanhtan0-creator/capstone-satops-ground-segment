import os, json, time, glob, shutil, fcntl, signal, argparse, threading, subprocess
from datetime import datetime, timezone, timedelta
from shared import atomic_write_json, update_sidecar, write_pipeline_log
from plan import run_plan
from trigger import run_trigger
from capture import run_capture
from decode import run_decode
from check import run_check
from store import run_store

STOP_REQUESTED = False

def _handle_sig(signum, frame):
    global STOP_REQUESTED
    STOP_REQUESTED = True

def get_code_version(base_dir):
    # Commit hash, plus "-dirty" if tracked files differ from that commit
    # (a sidecar must not claim the tagged commit when the code was edited).
    for d in [base_dir, os.path.dirname(os.path.abspath(__file__))]:
        try:
            out = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True).strip()
            if out:
                dirty = subprocess.check_output(["git", "-C", d, "status", "--porcelain", "--untracked-files=no"],
                                                stderr=subprocess.DEVNULL, text=True).strip()
                return out + ("-dirty" if dirty else "")
        except Exception:
            pass
    return "unknown"

def code_on_disk_changed(base_dir, running_ver):
    # The running process keeps the code it started with, but a crash restart or a
    # reboot loads whatever is on disk now. If someone checks out another branch in
    # the service folder mid-run, say so loudly instead of finding out after a restart.
    disk_ver = get_code_version(base_dir)
    return disk_ver if disk_ver != running_ver else None

def load_config_safe(cfg_path, last_cfg, base_dir):
    try:
        with open(cfg_path, "r") as f:
            return json.load(f)
    except Exception as exc:
        log_line(base_dir, "CONFIG", f"WARNING: Failed to reload {cfg_path} ({exc}); keeping previous valid config")
        return last_cfg

def active_config_path(base_dir):
    return os.path.join(base_dir, "state", "config_active.json")

def refresh_active_config(cfg_path, last_cfg, base_dir):
    """Re-read config.json; on success write it to state/config_active.json.
    Every stage is given config_active.json, never config.json itself, so a
    half-saved or broken manual edit can never reach plan/trigger/capture/decode/check."""
    cfg = load_config_safe(cfg_path, last_cfg, base_dir)
    if cfg and cfg is not last_cfg:
        atomic_write_json(active_config_path(base_dir), cfg)
    return cfg

def log_line(base_dir, stage, msg):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] [{stage}] {msg}"
    print(line, flush=True)
    write_pipeline_log(base_dir, line)

def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False

def already_started(base_dir, pass_id):
    # After a restart the in-memory "executed" set is empty. A pass that already
    # has a sidecar was started by an earlier run and must not be captured again
    # into the same folder (that would mix two runs in one record).
    return os.path.exists(os.path.join(base_dir, "passes", pass_id, "sidecar.json"))

def _capture_finished(sidecar):
    return (sidecar.get("outcome") is None and sidecar.get("capture_abort_reason") is None
            and bool(sidecar.get("actual_stop_utc")) and (sidecar.get("raw_iq_bytes") or 0) > 0)

def recover_orphans(base_dir, code_ver=None, requeue=None):
    state_dir = os.path.join(base_dir, "state")
    recovered = []
    for path in glob.glob(os.path.join(state_dir, "inflight_*.json")):
        try:
            info = json.load(open(path))
        except Exception:
            os.remove(path); continue
        if not _pid_alive(info.get("pid")):
            pid_str = info.get("pass_id")
            if pid_str:
                pdir = os.path.join(base_dir, "passes", pid_str)
                os.makedirs(pdir, exist_ok=True)
                sc_path = os.path.join(pdir, "sidecar.json")
                sc = {}
                if os.path.exists(sc_path):
                    try: sc = json.load(open(sc_path))
                    except Exception: sc = {}
                if requeue is not None and _capture_finished(sc):
                    # Capture completed before the restart; only decode/check/store were
                    # interrupted. The recording is good, so finish the job instead of
                    # calling it supervisor_restarted_mid_pass. Keep the inflight file:
                    # the worker removes it when the pass is catalogued.
                    requeue.append(pid_str)
                    continue
                for tmp_iq in glob.glob(os.path.join(pdir, "raw_baseband_tmp*")):
                    try: os.remove(tmp_iq)
                    except OSError: pass
                updates = {
                    "pass_id": pid_str, "satellite": info.get("satellite"), "aos_utc": info.get("aos_utc"),
                    "trigger_abort_reason": "supervisor_restarted_mid_pass",
                    "outcome": "FAILED", "outcome_reasons": ["supervisor_restarted_mid_pass"],
                }
                if code_ver:
                    updates["code_version"] = code_ver
                update_sidecar(os.path.join(pdir, "sidecar.json"), os.path.join(pdir, ".sidecar.lock"), updates)
                recovered.append(pid_str)
            os.remove(path)
    if recovered:
        run_store(base_dir)
    return recovered

def refresh_due(last_plan_ts, refresh_s, now_ts, seconds_to_wake, min_lead_s=120):
    """True when the schedule is older than refresh_s AND there are at least min_lead_s
    left before the next pass must be triggered (a plan that needs the network must never
    run into a pass). Run 1 bug: this was only evaluated between passes, so with passes
    10 h apart the "6 hourly" refresh happened every 10-12 h."""
    return (now_ts - last_plan_ts) >= refresh_s and seconds_to_wake > min_lead_s

def archive_schedule(base_dir, keep=20):
    """Copy state/schedule.json to logs/schedules/schedule_<UTC>.json after every plan, so the
    report can show what was scheduled at any time (a restart or a manual plan.py run
    overwrites state/schedule.json)."""
    src = os.path.join(base_dir, "state", "schedule.json")
    if not os.path.exists(src):
        return None
    d = os.path.join(base_dir, "logs", "schedules")
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, "schedule_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json")
    shutil.copyfile(src, dst)
    old = sorted(glob.glob(os.path.join(d, "schedule_*.json")))
    for f in old[:-keep]:
        try: os.remove(f)
        except OSError: pass
    return dst

def write_daily_summary(base_dir):
    cat = os.path.join(base_dir, "catalogue.jsonl")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    counts = {"CAPTURED": 0, "DEGRADED": 0, "FAILED": 0, "SKIPPED": 0}
    if os.path.exists(cat):
        for line in open(cat):
            if not line.strip(): continue
            e = json.loads(line)
            if str(e.get("aos_utc", "")).startswith(today):
                oc = e.get("outcome")
                if oc in counts: counts[oc] += 1
    out = os.path.join(base_dir, "logs", f"daily_summary_{today}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    atomic_write_json(out, {"date_utc": today, "counts": counts})

def _post_capture_worker(base_dir, cfg_path, pid, inflight, dec_override=None):
    # Every pass that reaches this point must end with an outcome and a catalogue
    # line, even if decode or check raises. A crash is a reason, not a disappearance.
    pdir = os.path.join(base_dir, "passes", pid)
    sc_path, sc_lock = os.path.join(pdir, "sidecar.json"), os.path.join(pdir, ".sidecar.lock")
    try:
        try:
            log_line(base_dir, "DECODE", f"Decoding {pid}")
            run_decode(base_dir, pid, cfg_path, cmd_override=dec_override)
        except Exception as exc:
            log_line(base_dir, "DECODE", f"ERROR: decode stage raised for {pid}: {exc!r}")
            update_sidecar(sc_path, sc_lock, {"decode_abort_reason": "decode_stage_exception",
                                              "decode_complete": False})
        try:
            log_line(base_dir, "CHECK", f"Checking products for {pid}")
            run_check(base_dir, pid, cfg_path)
        except Exception as exc:
            log_line(base_dir, "CHECK", f"ERROR: check stage raised for {pid}: {exc!r}")
            update_sidecar(sc_path, sc_lock, {"outcome": "FAILED", "outcome_reasons": ["check_stage_exception"]})
        log_line(base_dir, "STORE", f"Cataloguing & pruning for {pid}")
        run_store(base_dir)
    except Exception as exc:
        log_line(base_dir, "STORE", f"ERROR: store stage raised for {pid}: {exc!r}")
    finally:
        if os.path.exists(inflight):
            try: os.remove(inflight)
            except OSError: pass
        write_daily_summary(base_dir)

def execute_pass(base_dir, cfg_path, p_item, cap_override=None, dec_override=None, force_sync=False,
                 min_free_gib=None, code_ver=None, fast_dry=False, code_on_disk=None):
    cfg = json.load(open(cfg_path))
    pid = p_item["pass_id"]
    pdir = os.path.join(base_dir, "passes", pid)
    os.makedirs(pdir, exist_ok=True)
    aos = datetime.fromisoformat(p_item["aos_utc"].replace("Z", "+00:00"))
    los = datetime.fromisoformat(p_item["los_utc"].replace("Z", "+00:00"))
    dur = max(1, int((los - aos).total_seconds()) + cfg["scheduling"]["pre_aos_margin_s"] + cfg["scheduling"]["post_los_margin_s"])
    if fast_dry and cap_override:
        dur = 10
    sc_init = {
        "pass_id": pid, "satellite": p_item["satellite"], "norad_id": p_item["norad_id"],
        "frequency_hz": p_item["frequency_hz"], "pipeline_id": p_item["pipeline_id"],
        "aos_utc": p_item["aos_utc"], "los_utc": p_item["los_utc"],
        "max_elevation_deg": p_item["max_elevation_deg"], "planned_duration_s": dur,
    }
    if code_ver:
        sc_init["code_version"] = code_ver
    if code_on_disk:
        sc_init["code_on_disk_differs"] = code_on_disk
    update_sidecar(os.path.join(pdir, "sidecar.json"), os.path.join(pdir, ".sidecar.lock"), sc_init)
    inflight = os.path.join(base_dir, "state", f"inflight_{pid}.json")
    atomic_write_json(inflight, {"pass_id": pid, "pid": os.getpid(), "satellite": p_item["satellite"], "aos_utc": p_item["aos_utc"]})
    log_line(base_dir, "TRIGGER", f"Running trigger guards for {pid}")
    # Dry run only: pretend clock and dongle are fine for this one trigger call, then
    # put the real guards back (before, the fakes stayed in place for the whole process).
    import trigger as trig_mod
    real_guards = (trig_mod.check_clock_synced, trig_mod.check_dongle_present)
    if force_sync:
        trig_mod.check_clock_synced = lambda: True
        trig_mod.check_dongle_present = lambda: True
    try:
        triggered = run_trigger(base_dir, pid, cfg_path, min_free_gib=min_free_gib)
    finally:
        trig_mod.check_clock_synced, trig_mod.check_dongle_present = real_guards
    if triggered:
        log_line(base_dir, "CAPTURE", f"Capturing {pid} (duration={dur}s)")
        if run_capture(base_dir, pid, cfg_path, duration_s=dur, cmd_override=cap_override):
            t = threading.Thread(target=_post_capture_worker, args=(base_dir, cfg_path, pid, inflight, dec_override), daemon=False)
            t.start()
            return t
    log_line(base_dir, "CHECK", f"Checking products for {pid}")
    run_check(base_dir, pid, cfg_path)
    log_line(base_dir, "STORE", f"Cataloguing & pruning for {pid}")
    run_store(base_dir)
    if os.path.exists(inflight): os.remove(inflight)
    write_daily_summary(base_dir)
    return None

def run_supervisor(base_dir, cfg_path, dry_run=False, once=False, cap_override=None, dec_override=None,
                   fast_dry=False, min_free_gib=None, fake_schedule=None):
    global STOP_REQUESTED
    STOP_REQUESTED = False
    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)
    lock_path = os.path.join(base_dir, "state", "supervisor.lock")
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    lf = open(lock_path, "a")
    try:
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lf.close(); raise RuntimeError("Supervisor already running")
    workers = []
    try:
        code_ver = get_code_version(base_dir)
        log_line(base_dir, "SUPERVISOR", f"Starting, code_version={code_ver}")
        cfg = load_config_safe(cfg_path, None, base_dir)
        if not cfg:
            log_line(base_dir, "SUPERVISOR", f"FATAL: no valid config at {cfg_path}; refusing to start")
            raise SystemExit(2)
        os.makedirs(os.path.join(base_dir, "state"), exist_ok=True)
        atomic_write_json(active_config_path(base_dir), cfg)
        run_cfg = active_config_path(base_dir)
        leftover_fake = os.path.join(base_dir, "state", "fake_schedule.json")
        if os.path.exists(leftover_fake) and not fake_schedule:
            log_line(base_dir, "SUPERVISOR", f"WARNING: {leftover_fake} exists but --fake-schedule was not given; ignoring it and planning from TLEs")
        if fake_schedule:
            log_line(base_dir, "SUPERVISOR", f"WARNING: TEST MODE, schedule comes from {fake_schedule}, not from TLEs")
        requeue = []
        rec = recover_orphans(base_dir, code_ver=code_ver, requeue=requeue)
        if rec: log_line(base_dir, "SUPERVISOR", f"Recovered orphans: {rec}")
        for pid_rq in requeue:
            log_line(base_dir, "SUPERVISOR", f"Capture of {pid_rq} finished before restart; resuming decode/check/store")
            inflight_rq = os.path.join(base_dir, "state", f"inflight_{pid_rq}.json")
            w = threading.Thread(target=_post_capture_worker, args=(base_dir, run_cfg, pid_rq, inflight_rq, dec_override), daemon=False)
            w.start(); workers.append(w)
        last_plan, executed = 0.0, set()
        last_drift_check, drift_seen = 0.0, None
        while not STOP_REQUESTED:
            if time.time() - last_drift_check >= 60:
                last_drift_check = time.time()
                disk_ver = code_on_disk_changed(base_dir, code_ver)
                if disk_ver and disk_ver != drift_seen:
                    log_line(base_dir, "SUPERVISOR", f"WARNING: code on disk is now {disk_ver}, running code is {code_ver}; "
                                                     "a restart would run different code. Log this in INTERVENTIONS.md")
                drift_seen = disk_ver
            cfg = refresh_active_config(cfg_path, cfg, base_dir)
            refresh_s = cfg.get("scheduling", {}).get("refresh_interval_hours", 6) * 3600
            pre_m = cfg.get("scheduling", {}).get("pre_aos_margin_s", 60)
            if time.time() - last_plan >= refresh_s:
                log_line(base_dir, "PLAN", f"Refreshing schedule (dry_run={dry_run})")
                run_plan(base_dir, run_cfg, is_dry_run=dry_run, fake_schedule=fake_schedule)
                last_plan = time.time()
                archive_schedule(base_dir)
            sched_path = os.path.join(base_dir, "state", "schedule.json")
            sched = json.load(open(sched_path)) if os.path.exists(sched_path) else {"passes": []}
            now = datetime.now(timezone.utc)
            next_p = next((p for p in sched.get("passes", [])
                           if p.get("status") == "SCHEDULED" and p["pass_id"] not in executed
                           and not already_started(base_dir, p["pass_id"])
                           and datetime.fromisoformat(p["los_utc"].replace("Z", "+00:00")) > now), None)
            if not next_p:
                if once: break
                time.sleep(2); continue
            aos = datetime.fromisoformat(next_p["aos_utc"].replace("Z", "+00:00"))
            wake = now if (fast_dry and dry_run) else (aos - timedelta(seconds=pre_m))
            refresh_now = False
            while not STOP_REQUESTED and datetime.now(timezone.utc) < wake:
                if refresh_due(last_plan, refresh_s, time.time(), (wake - datetime.now(timezone.utc)).total_seconds()):
                    refresh_now = True
                    break
                time.sleep(min(2.0, max(0.2, (wake - datetime.now(timezone.utc)).total_seconds())))
            if STOP_REQUESTED: break
            if refresh_now:
                continue  # top of the loop re-plans and re-picks the next pass
            cfg = refresh_active_config(cfg_path, cfg, base_dir)
            w = execute_pass(base_dir, run_cfg, next_p, cap_override=cap_override, dec_override=dec_override,
                             force_sync=dry_run, min_free_gib=min_free_gib, code_ver=code_ver, fast_dry=fast_dry,
                             code_on_disk=drift_seen)
            if w is not None:
                workers.append(w)
            executed.add(next_p["pass_id"])
            if once: break
    finally:
        for w in workers:
            w.join(timeout=600)
        log_line(base_dir, "SUPERVISOR", "Shutting down cleanly and releasing supervisor.lock")
        fcntl.flock(lf, fcntl.LOCK_UN)
        lf.close()

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--config", default="config/config.json")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--fast-dry", action="store_true")
    p.add_argument("--capture-cmd-override", default=None)
    p.add_argument("--decode-cmd-override", default=None)
    p.add_argument("--min-free-gib", type=float, default=None)
    p.add_argument("--fake-schedule", default=None,
                   help="TEST ONLY: use this schedule file instead of TLE planning (logged as TEST MODE)")
    a = p.parse_args()
    run_supervisor(a.base_dir, a.config, a.dry_run, a.once, a.capture_cmd_override, a.decode_cmd_override,
                   a.fast_dry, a.min_free_gib, a.fake_schedule)
