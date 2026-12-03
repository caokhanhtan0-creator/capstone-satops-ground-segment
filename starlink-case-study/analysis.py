#!/usr/bin/env python3
"""Part B & Part C: Offline orbital shell clustering and Hanoi visibility/handover analysis."""
from __future__ import annotations

import csv
import glob
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
from skyfield.api import EarthSatellite, load, wgs84

STUDY_DIR = os.path.dirname(os.path.abspath(__file__))

# ==============================================================================
# EXPLICIT MODEL ASSUMPTIONS (NOT MEASURED SERVICE TELEMETRY)
# ==============================================================================
MIN_ELEVATION_DEG = 25.0         # ASSUMPTION: User terminal minimum elevation mask (deg)
CIRCULAR_ORBIT_ASSUMPTION = True # ASSUMPTION: Semi-major axis derived from period assuming e = 0
EARTH_MU_KM3_S2 = 398600.4418    # WGS-84 Earth gravitational parameter (km^3/s^2)
EARTH_RADIUS_KM = 6378.137       # WGS-84 Earth equatorial radius (km)

# Observer coordinates: Hanoi (same coordinates as Session 28)
HANOI_LAT_DEG = 21.0285
HANOI_LON_DEG = 105.8542
HANOI_ALT_M = 20.0

# Fixed UTC analysis timestamps inside the saved TLE snapshot window
FIXED_SNAPSHOT_UTC = "2026-11-25T09:00:00Z"
DAY_START_UTC = "2026-11-25T00:00:00Z"
HANDOVER_START_UTC = "2026-11-25T09:00:00Z"
HANDOVER_MINUTES = 60


def find_saved_tle(study_dir: str = STUDY_DIR) -> str:
    matches = sorted(glob.glob(os.path.join(study_dir, "starlink_*.tle")))
    assert matches, f"No saved starlink_*.tle file found in {study_dir}"
    return matches[-1]


def parse_tle_records(tle_path: str) -> list[tuple[int, str, str, str]]:
    lines = [ln.rstrip() for ln in open(tle_path, encoding="utf-8") if ln.strip()]
    recs: list[tuple[int, str, str, str]] = []
    i = 0
    while i < len(lines) - 2:
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            name = lines[i].strip()
            l1 = lines[i + 1].strip()
            l2 = lines[i + 2].strip()
            norad_id = int(l1[2:7])
            recs.append((norad_id, name, l1, l2))
            i += 3
        else:
            i += 1
    return recs


def period_and_circular_altitude(mean_motion_rev_day: float) -> tuple[float, float]:
    """Compute orbital period (min) and circular-orbit altitude (km) from mean motion."""
    assert CIRCULAR_ORBIT_ASSUMPTION
    period_min = 1440.0 / mean_motion_rev_day
    period_s = period_min * 60.0
    semi_major_km = (EARTH_MU_KM3_S2 * (period_s ** 2) / (4.0 * (math.pi ** 2))) ** (1.0 / 3.0)
    altitude_km = semi_major_km - EARTH_RADIUS_KM
    return period_min, altitude_km


def classify_shell_or_outlier(inc_deg: float, alt_km: float, ecc: float) -> tuple[str, bool, str]:
    """Classify each satellite into an empirical operational shell cluster or an explicit outlier category.

    Classification rule (derived from the empirical inclination/altitude clusters in the 2026-11-25 TLE file):
    - Five tight near-circular (e < 0.01) operational shells hold ~88% of the fleet:
      1. Shell ~53.2 deg Main (460-480 km)
      2. Shell ~43.0 deg Mid-Latitude (478-490 km)
      3. Shell ~97.3 deg Sun-Synchronous Polar (460-470 km)
      4. Shell ~70.0 deg High-Latitude (470-480 km)
      5. Shell ~350 km VLEO / Direct-to-Cell (43.0 deg & 53.2 deg, 345-362 km)
    - Satellites outside these tight operational bands are never deleted; they are flagged as outliers:
      * Orbit-raising / decaying transit band (< 345 km or 362-460 km)
      * Higher-altitude legacy operational shells (490-580 km)
      * Eccentric / non-standard inclination orbits
    """
    if ecc >= 0.01:
        return "Outlier: Eccentric / maneuvering orbit (e >= 0.01)", True, "eccentric_or_maneuvering"

    if 52.8 <= inc_deg <= 53.5 and 460.0 <= alt_km <= 480.0:
        return "Shell 1: ~53.2 deg Main (460-480 km)", False, "shell_53_2deg_main"
    if 42.8 <= inc_deg <= 43.2 and 478.0 <= alt_km <= 490.0:
        return "Shell 2: ~43.0 deg Mid-Latitude (478-490 km)", False, "shell_43_0deg_mid"
    if 97.0 <= inc_deg <= 97.6 and 460.0 <= alt_km <= 470.0:
        return "Shell 3: ~97.3 deg SSO Polar (460-470 km)", False, "shell_97_3deg_sso"
    if 69.8 <= inc_deg <= 70.2 and 470.0 <= alt_km <= 480.0:
        return "Shell 4: ~70.0 deg High-Latitude (470-480 km)", False, "shell_70_0deg_high"
    if (42.8 <= inc_deg <= 43.2 or 52.8 <= inc_deg <= 53.5) and 345.0 <= alt_km <= 362.0:
        return "Shell 5: ~350 km VLEO / DTC (43 & 53.2 deg, 345-362 km)", False, "shell_350km_vleo"

    if alt_km < 345.0:
        return "Outlier: Final deorbit / below VLEO (< 345 km)", True, "final_deorbit_below_345km"
    if 362.0 < alt_km < 460.0:
        return "Outlier: Orbit-raising or decaying transit (362-460 km)", True, "raising_or_decaying_transit"
    if alt_km > 480.0:
        return "Outlier: Higher-altitude legacy shells (> 480 km)", True, "higher_altitude_legacy"

    return "Outlier: Non-standard inclination / transitional band", True, "nonstandard_inclination"


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def simulate_handover_at_step(
    sat_objs: list[tuple[int, str, EarthSatellite]],
    hanoi: Any,
    ts: Any,
    dt_start: datetime,
    duration_minutes: int,
    step_seconds: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Simulate highest-elevation satellite handover over duration_minutes at step_seconds resolution."""
    total_seconds = duration_minutes * 60
    n_steps = (total_seconds // step_seconds) + 1
    ho_dts = [dt_start + timedelta(seconds=step_seconds * k) for k in range(n_steps)]
    t_ho = ts.from_datetimes(ho_dts)

    n_sats = len(sat_objs)
    el_matrix = np.empty((n_sats, n_steps), dtype=np.float32)
    for idx, (_, _, sat_obj) in enumerate(sat_objs):
        el_matrix[idx, :] = (sat_obj - hanoi).at(t_ho).altaz()[0].degrees

    best_indices = np.argmax(el_matrix, axis=0)
    best_els = el_matrix[best_indices, np.arange(n_steps)]

    ho_rows: list[dict[str, Any]] = []
    handover_count = 0
    prev_nid: int | None = None
    streak_samples: list[int] = []
    cur_streak = 0

    for k_idx, (dt_step, s_idx, el_val) in enumerate(zip(ho_dts, best_indices.tolist(), best_els.tolist())):
        nid, name, _ = sat_objs[s_idx]
        is_above_mask = float(el_val) >= MIN_ELEVATION_DEG
        ho_flag = False
        if prev_nid is not None and nid != prev_nid:
            handover_count += 1
            ho_flag = True
            streak_samples.append(cur_streak)
            cur_streak = 1
        else:
            cur_streak += 1
        prev_nid = nid
        ho_rows.append({
            "step_index": k_idx,
            "elapsed_seconds": k_idx * step_seconds,
            "time_utc": dt_step.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "best_norad_id": nid,
            "best_satellite": name,
            "elevation_deg": round(float(el_val), 2),
            "above_25deg_mask": is_above_mask,
            "handover_from_prev": ho_flag,
        })
    streak_samples.append(cur_streak)

    dwell_seconds = sorted(s_cnt * step_seconds for s_cnt in streak_samples)
    mid = len(dwell_seconds) // 2
    if len(dwell_seconds) % 2 == 1:
        median_dwell_s = float(dwell_seconds[mid])
    else:
        median_dwell_s = (dwell_seconds[mid - 1] + dwell_seconds[mid]) / 2.0

    stats = {
        "start_utc": dt_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_minutes": duration_minutes,
        "step_seconds": step_seconds,
        "samples": n_steps,
        "total_switches": handover_count,
        "unique_best_satellites": len({r["best_norad_id"] for r in ho_rows}),
        "min_dwell_seconds": int(dwell_seconds[0]),
        "median_dwell_seconds": round(median_dwell_s, 1),
        "max_dwell_seconds": int(dwell_seconds[-1]),
        "avg_dwell_seconds": round(sum(dwell_seconds) / len(dwell_seconds), 2),
    }
    return stats, ho_rows


def run_analysis(tle_path: str | None = None, study_dir: str = STUDY_DIR) -> dict[str, Any]:
    tle_path = tle_path or find_saved_tle(study_dir)
    records = parse_tle_records(tle_path)
    ts = load.timescale(builtin=True)

    sat_rows: list[dict[str, Any]] = []
    sat_objs: list[tuple[int, str, EarthSatellite]] = []

    for nid, name, l1, l2 in records:
        inc_deg = float(l2[8:16].strip())
        ecc = float("0." + l2[26:33].strip())
        mean_motion = float(l2[52:63].strip())
        period_min, alt_km = period_and_circular_altitude(mean_motion)
        sat_obj = EarthSatellite(l1, l2, name, ts)
        epoch_utc = sat_obj.epoch.utc_datetime().strftime("%Y-%m-%dT%H:%M:%SZ")
        cluster_label, is_outlier, cluster_code = classify_shell_or_outlier(inc_deg, alt_km, ecc)

        sat_rows.append({
            "norad_id": nid,
            "name": name,
            "epoch_utc": epoch_utc,
            "inclination_deg": round(inc_deg, 4),
            "eccentricity": round(ecc, 7),
            "mean_motion_rev_day": round(mean_motion, 8),
            "period_min": round(period_min, 3),
            "altitude_km": round(alt_km, 2),
            "cluster": cluster_label,
            "is_outlier": is_outlier,
            "cluster_code": cluster_code,
        })
        sat_objs.append((nid, name, sat_obj))

    sat_csv_path = os.path.join(study_dir, "satellites.csv")
    with open(sat_csv_path, "w", newline="", encoding="utf-8") as f:
        fields = [
            "norad_id", "name", "epoch_utc", "inclination_deg", "eccentricity",
            "mean_motion_rev_day", "period_min", "altitude_km", "cluster", "is_outlier",
        ]
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sat_rows)

    # Summarize clusters and outliers (Part B)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in sat_rows:
        grouped[r["cluster"]].append(r)

    shell_table: list[dict[str, Any]] = []
    outlier_table: list[dict[str, Any]] = []
    for cl_name, items in sorted(grouped.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        incs = [x["inclination_deg"] for x in items]
        alts = [x["altitude_km"] for x in items]
        pers = [x["period_min"] for x in items]
        entry = {
            "cluster": cl_name,
            "inclination_range_deg": f"{min(incs):.2f} - {max(incs):.2f}",
            "altitude_range_km": f"{min(alts):.2f} - {max(alts):.2f}",
            "period_range_min": f"{min(pers):.2f} - {max(pers):.2f}",
            "satellite_count": len(items),
            "pct_of_file": round((len(items) / len(sat_rows)) * 100.0, 2),
        }
        if items[0]["is_outlier"]:
            entry["sample_satellites"] = [x["name"] for x in sorted(items, key=lambda z: z["altitude_km"])[:5]]
            outlier_table.append(entry)
        else:
            shell_table.append(entry)

    # Part C: Hanoi visibility and handover simulations (vectorized over time arrays)
    hanoi = wgs84.latlon(HANOI_LAT_DEG, HANOI_LON_DEG, elevation_m=HANOI_ALT_M)

    # (a) Fixed snapshot at FIXED_SNAPSHOT_UTC
    dt_snap = _parse_utc(FIXED_SNAPSHOT_UTC)
    t_snap = ts.from_datetime(dt_snap)
    visible_snap: list[dict[str, Any]] = []
    for nid, name, sat_obj in sat_objs:
        alt, az, dist = (sat_obj - hanoi).at(t_snap).altaz()
        el_deg = float(alt.degrees)
        if el_deg >= MIN_ELEVATION_DEG:
            visible_snap.append({
                "time_utc": FIXED_SNAPSHOT_UTC,
                "norad_id": nid,
                "name": name,
                "elevation_deg": round(el_deg, 2),
                "azimuth_deg": round(float(az.degrees), 2),
                "slant_range_km": round(float(dist.km), 2),
            })
    visible_snap.sort(key=lambda r: -r["elevation_deg"])
    snap_csv_path = os.path.join(study_dir, "hanoi_snapshot.csv")
    with open(snap_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["time_utc", "norad_id", "name", "elevation_deg", "azimuth_deg", "slant_range_km"]
        )
        writer.writeheader()
        writer.writerows(visible_snap)

    # (b) Every 5 minutes for 24 hours (288 steps)
    dt_day0 = _parse_utc(DAY_START_UTC)
    day_dts = [dt_day0 + timedelta(minutes=5 * k) for k in range(288)]
    t_day = ts.from_datetimes(day_dts)
    counts_24h = np.zeros(len(day_dts), dtype=np.int32)
    for _, _, sat_obj in sat_objs:
        el_arr = (sat_obj - hanoi).at(t_day).altaz()[0].degrees
        counts_24h += (el_arr >= MIN_ELEVATION_DEG)

    counts_csv_path = os.path.join(study_dir, "hanoi_24h_counts.csv")
    with open(counts_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["time_utc", "satellites_above_25deg"])
        writer.writeheader()
        for dt_step, cnt in zip(day_dts, counts_24h.tolist()):
            writer.writerow({"time_utc": dt_step.strftime("%Y-%m-%dT%H:%M:%SZ"), "satellites_above_25deg": int(cnt)})

    # (c) Highest satellite over 1 hour at 10-second and 5-second sampling steps
    dt_ho0 = _parse_utc(HANDOVER_START_UTC)
    ho_10s_stats, ho_10s_rows = simulate_handover_at_step(
        sat_objs, hanoi, ts, dt_ho0, HANDOVER_MINUTES, step_seconds=10
    )
    ho_5s_stats, ho_5s_rows = simulate_handover_at_step(
        sat_objs, hanoi, ts, dt_ho0, HANDOVER_MINUTES, step_seconds=5
    )

    ho_10s_csv_path = os.path.join(study_dir, "hanoi_1h_handovers_10s.csv")
    with open(ho_10s_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "step_index", "elapsed_seconds", "time_utc", "best_norad_id", "best_satellite",
                "elevation_deg", "above_25deg_mask", "handover_from_prev",
            ],
        )
        writer.writeheader()
        writer.writerows(ho_10s_rows)

    ho_5s_csv_path = os.path.join(study_dir, "hanoi_1h_handovers_5s.csv")
    with open(ho_5s_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "step_index", "elapsed_seconds", "time_utc", "best_norad_id", "best_satellite",
                "elevation_deg", "above_25deg_mask", "handover_from_prev",
            ],
        )
        writer.writeheader()
        writer.writerows(ho_5s_rows)

    summary = {
        "tle_file": os.path.basename(tle_path),
        "total_satellites": len(sat_rows),
        "assumptions": {
            "min_elevation_deg": MIN_ELEVATION_DEG,
            "circular_orbit_assumption": CIRCULAR_ORBIT_ASSUMPTION,
            "earth_mu_km3_s2": EARTH_MU_KM3_S2,
            "earth_radius_km": EARTH_RADIUS_KM,
            "observer_hanoi": {"lat_deg": HANOI_LAT_DEG, "lon_deg": HANOI_LON_DEG, "alt_m": HANOI_ALT_M},
        },
        "part_b_shells": shell_table,
        "part_b_outliers": outlier_table,
        "part_b_outlier_total": sum(x["satellite_count"] for x in outlier_table),
        "part_c_hanoi": {
            "fixed_snapshot_utc": FIXED_SNAPSHOT_UTC,
            "snapshot_count_above_25deg": len(visible_snap),
            "snapshot_top_satellite": visible_snap[0] if visible_snap else None,
            "day_24h_start_utc": DAY_START_UTC,
            "day_24h_step_minutes": 5,
            "day_24h_samples": len(day_dts),
            "day_24h_min_count": int(np.min(counts_24h)),
            "day_24h_avg_count": round(float(np.mean(counts_24h)), 2),
            "day_24h_max_count": int(np.max(counts_24h)),
            "handover_1h_10s": ho_10s_stats,
            "handover_1h_5s": ho_5s_stats,
        },
    }
    summary_path = os.path.join(study_dir, "analysis_summary.json")
    with open(summary_path, "w", encoding="utf-8") as sf:
        json.dump(summary, sf, indent=2)
    return summary


if __name__ == "__main__":
    res = run_analysis()
    print(json.dumps(res, indent=2))
