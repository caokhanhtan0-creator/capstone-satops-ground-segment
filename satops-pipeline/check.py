import os, glob, json, argparse
from datetime import datetime, timezone, timedelta
from shared import update_sidecar

CADU_FRAME_BYTES = 1024  # Confirmed in /usr/share/satdump/pipelines/Meteor-M.json (cadu_size=8192 bits)

def get_metrics(pass_dir):
    prod_dir = os.path.join(pass_dir, "products")
    cadu_files = glob.glob(os.path.join(prod_dir, "*.cadu"))
    cadu_bytes = sum(os.path.getsize(p) for p in cadu_files if os.path.isfile(p))
    cadu_frames = cadu_bytes // CADU_FRAME_BYTES
    png_files = glob.glob(os.path.join(prod_dir, "**", "*.png"), recursive=True)
    return {
        "cadu_bytes": cadu_bytes,
        "cadu_frames_decoded": cadu_frames,
        "png_count": len(png_files),
    }

def classify_pass(trigger_abort, capture_abort, decode_abort, cadu_frames, min_frames,
                  decode_complete=True, completeness_ratio=None, min_completeness=0.95):
    if trigger_abort:
        if trigger_abort in ("supervisor_restarted_mid_pass", "missed_pass_window"):
            return "FAILED", trigger_abort
        return "SKIPPED", trigger_abort
    if capture_abort:
        return "FAILED", capture_abort
    if decode_abort:
        return "FAILED", decode_abort
    if decode_complete is False:
        return "FAILED", "decoder_incomplete"
    if cadu_frames < min_frames:
        return "FAILED", "no_signal_lock_or_flat_image"
    if completeness_ratio is not None and completeness_ratio < min_completeness:
        return "DEGRADED", "incomplete_iq_capture"
    return "CAPTURED", None

def run_check(base_dir, pass_id, config_path):
    pass_dir = os.path.join(base_dir, "passes", pass_id)
    sidecar_path = os.path.join(pass_dir, "sidecar.json")
    lock_path = os.path.join(pass_dir, ".sidecar.lock")
    cfg = json.load(open(config_path))
    sidecar = json.load(open(sidecar_path))
    if sidecar.get("outcome") in ("SKIPPED", "FAILED"):
        return
    metrics = get_metrics(pass_dir)
    q_cfg = cfg.get("quality", {})
    min_frames = q_cfg.get("min_cadu_frames", 100)
    min_comp = q_cfg.get("min_sample_completeness_ratio", 0.95)
    planned_dur = sidecar.get("planned_duration_s")
    sr = sidecar.get("sample_rate_hz", cfg.get("sdr", {}).get("sample_rate_hz", 1024000))
    raw_bytes = sidecar.get("raw_iq_bytes")
    exp_bytes, comp_ratio = None, None
    if planned_dur and raw_bytes is not None:
        exp_bytes = int(sr * 4 * planned_dur)
        comp_ratio = round(raw_bytes / exp_bytes, 4) if exp_bytes > 0 else 0.0
    metrics["expected_iq_bytes"] = exp_bytes
    metrics["sample_completeness_ratio"] = comp_ratio
    outcome, reason = classify_pass(
        sidecar.get("trigger_abort_reason"),
        sidecar.get("capture_abort_reason"),
        sidecar.get("decode_abort_reason"),
        metrics["cadu_frames_decoded"],
        min_frames,
        decode_complete=sidecar.get("decode_complete", False),
        completeness_ratio=comp_ratio,
        min_completeness=min_comp,
    )
    reasons = [reason] if reason else []
    if outcome == "FAILED" and comp_ratio is not None and comp_ratio < min_comp and "incomplete_iq_capture" not in reasons:
        reasons.append("incomplete_iq_capture")
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    anchor = sidecar.get("actual_stop_utc") or now_utc
    anchor_dt = datetime.fromisoformat(anchor.replace("Z", "+00:00"))
    keep_h = cfg["storage"]["keep_captured_iq_hours"] if outcome in ("CAPTURED", "DEGRADED") else cfg["storage"]["keep_failed_iq_hours"]
    del_dt = anchor_dt + timedelta(hours=keep_h)
    update_sidecar(sidecar_path, lock_path, {
        "checked_at_utc": now_utc, "outcome": outcome,
        "outcome_reasons": reasons,
        "checks": metrics, "raw_iq_kept": True,
        "raw_iq_delete_after_utc": del_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    })

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--pass-id", required=True)
    p.add_argument("--config", default="config/config.json")
    a = p.parse_args()
    run_check(a.base_dir, a.pass_id, a.config)
