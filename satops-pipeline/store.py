import os, json, argparse, glob
from datetime import datetime, timezone
from shared import update_sidecar, append_catalogue, locked_file

def run_store(base_dir, now_utc_iso=None):
    # The background decode worker and the main loop can both call run_store.
    # One store at a time, otherwise both can see "outcome set, not stored" and
    # append the same pass to the catalogue twice.
    os.makedirs(os.path.join(base_dir, "state"), exist_ok=True)
    with locked_file(os.path.join(base_dir, "state", "store.lock")):
        _run_store_locked(base_dir, now_utc_iso)

def _run_store_locked(base_dir, now_utc_iso=None):
    now = datetime.fromisoformat(now_utc_iso.replace("Z", "+00:00")) if now_utc_iso else datetime.now(timezone.utc)
    passes_dir = os.path.join(base_dir, "passes")
    catalogue_path = os.path.join(base_dir, "catalogue.jsonl")
    catalogue_lock = os.path.join(base_dir, "state", "catalogue.lock")
    
    if not os.path.exists(passes_dir):
        return
        
    for pass_id in os.listdir(passes_dir):
        pass_dir = os.path.join(passes_dir, pass_id)
        sidecar_path = os.path.join(pass_dir, "sidecar.json")
        lock_path = os.path.join(pass_dir, ".sidecar.lock")
        if not os.path.exists(sidecar_path):
            continue
            
        with open(sidecar_path, "r") as f:
            sidecar = json.load(f)
            
        # 1. Prune expired IQ files
        del_after = sidecar.get("raw_iq_delete_after_utc")
        if del_after and sidecar.get("raw_iq_kept", False):
            del_dt = datetime.fromisoformat(del_after.replace("Z", "+00:00"))
            if now >= del_dt:
                iq_files = glob.glob(os.path.join(pass_dir, "*.cs16"))
                for iq in iq_files:
                    try:
                        os.remove(iq)
                    except OSError:
                        pass
                update_sidecar(sidecar_path, lock_path, {"raw_iq_kept": False})
                
        # 2. Catalogue finalized passes
        if sidecar.get("outcome") is not None and sidecar.get("stored_at_utc") is None:
            now_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            entry = {
                "pass_id": pass_id,
                "satellite": sidecar.get("satellite"),
                "aos_utc": sidecar.get("aos_utc"),
                "outcome": sidecar.get("outcome"),
                "outcome_reasons": sidecar.get("outcome_reasons", []),
                "max_elevation_deg": sidecar.get("max_elevation_deg"),
                "code_version": sidecar.get("code_version"),
            }
            append_catalogue(catalogue_path, catalogue_lock, entry)
            update_sidecar(sidecar_path, lock_path, {"stored_at_utc": now_str})
            
            # Clean inflight orphan if exists
            inflight = os.path.join(base_dir, "state", f"inflight_{pass_id}.json")
            if os.path.exists(inflight):
                os.remove(inflight)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-dir", default=".")
    parser.add_argument("--now-utc")
    args = parser.parse_args()
    run_store(args.base_dir, args.now_utc)
