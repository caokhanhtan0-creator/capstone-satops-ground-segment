import os, json, argparse, urllib.request
from datetime import datetime, timezone, timedelta
from skyfield.api import load, Topos, EarthSatellite
from shared import atomic_write_json

def validate_checksum(line):
    line = line.strip()
    if len(line) < 69 or not line[-1].isdigit():
        return False
    s = sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in line[:68])
    return (s % 10) == int(line[68])

def fetch_tle(url_template, norad_id, timeout, user_agent="satops-pipeline/1.0"):
    url = url_template.replace("{norad_id}", str(norad_id))
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        lines = urllib.request.urlopen(req, timeout=timeout).read().decode().strip().splitlines()
        if len(lines) >= 3 and lines[1].startswith("1 ") and lines[2].startswith("2 "):
            if validate_checksum(lines[1]) and validate_checksum(lines[2]):
                return [lines[0].strip(), lines[1].strip(), lines[2].strip()]
    except Exception:
        pass
    return None

def classify_and_resolve(raw_passes, sched_cfg):
    max_age, min_el = sched_cfg["tle_max_age_hours"], sched_cfg["min_max_elevation_deg"]
    pre_m, post_m, gap = sched_cfg["pre_aos_margin_s"], sched_cfg["post_los_margin_s"], sched_cfg["min_inter_pass_gap_s"]
    for p in raw_passes:
        if p.get("tle_age_at_aos_hours", 0.0) > max_age:
            p["status"], p["skip_reason"] = "SKIPPED", "tle_stale_or_unavailable"
        elif p["max_elevation_deg"] < min_el:
            p["status"], p["skip_reason"] = "SKIPPED", "below_min_elevation"
        else:
            p["status"], p["skip_reason"] = "SCHEDULED", None
    ranked = sorted(raw_passes, key=lambda p: (-p["max_elevation_deg"], p["aos_utc"], p["norad_id"]))
    kept = []
    for p in ranked:
        if p["status"] != "SCHEDULED":
            continue
        aos = datetime.fromisoformat(p["aos_utc"].replace("Z", "+00:00"))
        los = datetime.fromisoformat(p["los_utc"].replace("Z", "+00:00"))
        ws, we = aos - timedelta(seconds=pre_m), los + timedelta(seconds=post_m)
        if any(not (we + timedelta(seconds=gap) <= ks or ws >= ke + timedelta(seconds=gap)) for ks, ke in kept):
            p["status"], p["skip_reason"] = "SKIPPED", "overlap_lower_elevation"
        else:
            kept.append((ws, we))
    return sorted(ranked, key=lambda p: p["aos_utc"])

def predict_passes(cfg, sat_blocks, start, end, ts=None):
    """sat_blocks: list of (satellite_cfg, [name, line1, line2]). Returns raw passes with AOS in [start, end)."""
    ts = ts or load.timescale()
    st = cfg["station"]
    station = Topos(latitude_degrees=st["latitude_deg"], longitude_degrees=st["longitude_deg"], elevation_m=st["altitude_m"])
    t0, t1 = ts.from_datetime(start), ts.from_datetime(end)
    raw_passes = []
    for s, blk in sat_blocks:
        nid = s["norad_id"]
        sat = EarthSatellite(blk[1], blk[2], s["name"], ts)
        ep = sat.epoch.utc_datetime()
        times, events = sat.find_events(station, t0, t1, altitude_degrees=0.0)
        for j in range(len(events)):
            if events[j] == 0 and j + 2 < len(events) and events[j + 2] == 2:
                aos, los = times[j].utc_datetime(), times[j + 2].utc_datetime()
                if aos < start:
                    continue
                alt = round(float((sat - station).at(times[j + 1]).altaz()[0].degrees), 2)
                raw_passes.append({
                    "pass_id": f"{s['name'].replace(' ', '_')}_{aos.strftime('%Y%m%dT%H%M%SZ')}",
                    "satellite": s["name"], "norad_id": nid, "frequency_hz": s["frequency_hz"],
                    "pipeline_id": s["pipeline_id"], "aos_utc": aos.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "los_utc": los.strftime("%Y-%m-%dT%H:%M:%SZ"), "max_elevation_deg": alt,
                    "tle_age_at_aos_hours": round((aos - ep).total_seconds() / 3600.0, 2),
                })
    return raw_passes

def run_plan(base_dir, config_path, is_dry_run=False, fake_schedule=None):
    # Test schedules are used ONLY when passed explicitly (supervisor --fake-schedule).
    # A file left behind in state/ after a hardening test must never replace the real plan.
    if fake_schedule:
        with open(fake_schedule) as f:
            fake = json.load(f)
        for p in fake.get("passes", []):
            p["schedule_source"] = "fake"
        fake["schedule_source"] = "fake:" + os.path.abspath(fake_schedule)
        os.makedirs(os.path.join(base_dir, "state"), exist_ok=True)
        atomic_write_json(os.path.join(base_dir, "state", "schedule.json"), fake)
        return
    cfg = json.load(open(config_path))
    state_dir = os.path.join(base_dir, "state")
    os.makedirs(state_dir, exist_ok=True)
    tle_cache = os.path.join(state_dir, "meteor.tle")
    cached = {}
    if os.path.exists(tle_cache):
        lines = open(tle_cache).read().splitlines()
        for i in range(0, len(lines) - 2, 3):
            if lines[i + 1].startswith("1 "):
                cached[int(lines[i + 1][2:7])] = lines[i:i + 3]
    now = datetime.now(timezone.utc)
    sat_blocks, new_cache, tle_cfg = [], [], cfg["tle"]
    for s in cfg["satellites"]:
        nid = s["norad_id"]
        blk = None if is_dry_run else fetch_tle(tle_cfg["url_template"], nid, tle_cfg.get("timeout_s", 15), tle_cfg.get("user_agent", "satops-pipeline/1.0"))
        blk = blk or cached.get(nid)
        if not blk:
            continue
        new_cache.extend(blk)
        sat_blocks.append((s, blk))
    raw_passes = predict_passes(cfg, sat_blocks, now, now + timedelta(hours=24))
    if new_cache:
        open(tle_cache + ".tmp", "w").write("\n".join(new_cache) + "\n")
        os.replace(tle_cache + ".tmp", tle_cache)
    final_passes = classify_and_resolve(raw_passes, cfg["scheduling"])
    plan_err = None if (final_passes or is_dry_run or new_cache) else "tle_stale_or_unavailable"
    if is_dry_run:
        dry_aos, s0 = now + timedelta(seconds=120), cfg["satellites"][0]
        final_passes.insert(0, {
            "pass_id": f"DRYRUN_{dry_aos.strftime('%Y%m%dT%H%M%SZ')}", "satellite": s0["name"],
            "norad_id": s0["norad_id"], "frequency_hz": s0["frequency_hz"], "pipeline_id": s0["pipeline_id"],
            "aos_utc": dry_aos.strftime("%Y-%m-%dT%H:%M:%SZ"), "los_utc": (dry_aos + timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "max_elevation_deg": 45.0, "tle_age_at_aos_hours": 0.0, "status": "SCHEDULED", "skip_reason": None,
        })
    atomic_write_json(os.path.join(state_dir, "schedule.json"), {"generated_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "plan_error": plan_err, "passes": final_passes})

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base-dir", default=".")
    p.add_argument("--config", default="config/config.json")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    run_plan(a.base_dir, a.config, a.dry_run)
