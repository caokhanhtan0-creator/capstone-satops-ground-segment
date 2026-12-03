#!/usr/bin/env python3
"""Part A & Part B: Predict 24-hour contact windows for the satellite fleet across 3 ground stations."""
from __future__ import annotations

import argparse
import csv
import json
import os
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from skyfield.api import EarthSatellite, load, wgs84

FLEET_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TLE_PATH = os.path.join(FLEET_DIR, "fleet.tle")
DEFAULT_CSV_PATH = os.path.join(FLEET_DIR, "windows.csv")
DEFAULT_SUMMARY_PATH = os.path.join(FLEET_DIR, "part_b_summary.json")

# Fixed 24-hour evaluation window (UTC) and elevation mask (Part A)
WINDOW_START_UTC = "2026-11-25T00:00:00Z"
WINDOW_END_UTC = "2026-11-26T00:00:00Z"
ELEVATION_MASK_DEG = 10.0

# Target fleet: METEOR-M2 3 & METEOR-M2 4 (from satops-pipeline) + 3 active CelesTrak satellites
TARGET_NORAD_IDS = [
    57166,  # METEOR-M2 3 (polar SSO weather)
    59051,  # METEOR-M2 4 (polar SSO weather)
    33591,  # NOAA 19 (polar SSO weather)
    43013,  # NOAA 20 / JPSS-1 (polar SSO weather)
    25544,  # ISS (ZARYA) (51.6 deg inclined LEO)
]

# Fixed 3-station network (Part A)
STATIONS: dict[str, dict[str, float]] = {
    "Hanoi": {"lat_deg": 21.0285, "lon_deg": 105.8542, "alt_m": 20.0},
    "Nairobi": {"lat_deg": -1.2921, "lon_deg": 36.8219, "alt_m": 1795.0},
    "Svalbard": {"lat_deg": 78.2232, "lon_deg": 15.6267, "alt_m": 450.0},
}


def validate_tle_checksum(line: str) -> bool:
    line = line.strip()
    if len(line) < 69 or not line[-1].isdigit():
        return False
    total = sum(int(ch) if ch.isdigit() else (1 if ch == "-" else 0) for ch in line[:68])
    return (total % 10) == int(line[68])


def parse_tle_file(path: str) -> list[tuple[int, str, str, str]]:
    lines = [ln.rstrip() for ln in open(path, encoding="utf-8") if ln.strip()]
    sats: list[tuple[int, str, str, str]] = []
    i = 0
    while i < len(lines) - 2:
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            name = lines[i].strip()
            l1 = lines[i + 1].strip()
            l2 = lines[i + 2].strip()
            assert validate_tle_checksum(l1) and validate_tle_checksum(l2), f"Bad TLE checksum for {name}"
            norad_id = int(l1[2:7])
            sats.append((norad_id, name, l1, l2))
            i += 3
        else:
            i += 1
    return sats


def fetch_fleet_tle(out_path: str) -> None:
    """Fetch fresh TLE blocks from CelesTrak once and freeze them into fleet.tle."""
    blocks: list[str] = []
    for nid in TARGET_NORAD_IDS:
        url = f"https://celestrak.org/NORAD/elements/gp.php?CATNR={nid}&FORMAT=TLE"
        req = urllib.request.Request(url, headers={"User-Agent": "satops-internship-ss28/1.0"})
        raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8").strip().splitlines()
        assert len(raw) >= 3 and raw[1].startswith("1 ") and raw[2].startswith("2 "), f"Failed TLE for {nid}: {raw}"
        assert validate_tle_checksum(raw[1]) and validate_tle_checksum(raw[2]), f"Invalid checksum for {nid}"
        blocks.extend([raw[0].strip(), raw[1].strip(), raw[2].strip()])
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks) + "\n")
    print(f"Saved {len(TARGET_NORAD_IDS)} TLE sets to {out_path}")


def _parse_utc(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_windows(
    tle_path: str = DEFAULT_TLE_PATH,
    start_utc: str = WINDOW_START_UTC,
    end_utc: str = WINDOW_END_UTC,
    min_el_deg: float = ELEVATION_MASK_DEG,
) -> list[dict[str, Any]]:
    """Compute contact windows with AOS in [start_utc, end_utc) and max elevation >= min_el_deg.

    Boundary handling rule:
    - Search slightly past end_utc (+30 min) so any pass starting before end_utc gets its true LOS.
    - Discard any pass whose AOS < start_utc or AOS >= end_utc (matches Session 22 plan.py convention).
    """
    ts = load.timescale(builtin=True)
    dt_start = _parse_utc(start_utc)
    dt_end = _parse_utc(end_utc)
    t0 = ts.from_datetime(dt_start)
    t1 = ts.from_datetime(dt_end + timedelta(minutes=30))

    sats = parse_tle_file(tle_path)
    windows: list[dict[str, Any]] = []

    for st_name, st_cfg in STATIONS.items():
        observer = wgs84.latlon(st_cfg["lat_deg"], st_cfg["lon_deg"], elevation_m=st_cfg["alt_m"])
        for nid, sat_name, l1, l2 in sats:
            sat = EarthSatellite(l1, l2, sat_name, ts)
            times, events = sat.find_events(observer, t0, t1, altitude_degrees=min_el_deg)
            j = 0
            while j < len(events):
                if events[j] == 0:
                    # Find matching set event (2)
                    end_idx = None
                    culm_idx = None
                    for k in range(j + 1, len(events)):
                        if events[k] == 1 and culm_idx is None:
                            culm_idx = k
                        elif events[k] == 2:
                            end_idx = k
                            break
                    if end_idx is not None:
                        aos_dt = times[j].utc_datetime().replace(microsecond=0)
                        los_dt = times[end_idx].utc_datetime().replace(microsecond=0)
                        if dt_start <= aos_dt < dt_end and los_dt > aos_dt:
                            tca_t = times[culm_idx] if culm_idx is not None else times[j]
                            max_el = round(float((sat - observer).at(tca_t).altaz()[0].degrees), 2)
                            if max_el >= min_el_deg:
                                dur_min = round((los_dt - aos_dt).total_seconds() / 60.0, 2)
                                windows.append({
                                    "satellite": sat_name,
                                    "norad_id": nid,
                                    "station": st_name,
                                    "start_utc": _fmt_utc(aos_dt),
                                    "end_utc": _fmt_utc(los_dt),
                                    "duration_min": dur_min,
                                    "max_el_deg": max_el,
                                })
                        j = end_idx + 1
                        continue
                j += 1

    windows.sort(key=lambda w: (w["start_utc"], w["end_utc"], w["satellite"], w["station"]))
    return windows


def summarize_windows(
    windows: list[dict[str, Any]],
    sat_names: list[str],
    start_utc: str = WINDOW_START_UTC,
    end_utc: str = WINDOW_END_UTC,
) -> dict[str, Any]:
    dt_start = _parse_utc(start_utc)
    dt_end = _parse_utc(end_utc)

    per_sat: dict[str, Any] = {}
    for sat in sat_names:
        sat_wins = [w for w in windows if w["satellite"] == sat]
        by_st = {st: sum(1 for w in sat_wins if w["station"] == st) for st in STATIONS}
        total_contact_min = round(sum(w["duration_min"] for w in sat_wins), 2)

        # Merge overlapping intervals across all 3 stations to compute longest gap between contacts
        intervals = sorted((_parse_utc(w["start_utc"]), _parse_utc(w["end_utc"])) for w in sat_wins)
        merged: list[tuple[datetime, datetime]] = []
        for s_dt, e_dt in intervals:
            if not merged or s_dt > merged[-1][1]:
                merged.append((s_dt, e_dt))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e_dt))

        gaps_min: list[float] = []
        if not merged:
            gaps_min.append(round((dt_end - dt_start).total_seconds() / 60.0, 2))
        else:
            gaps_min.append(round(max(0.0, (merged[0][0] - dt_start).total_seconds() / 60.0), 2))
            for idx in range(len(merged) - 1):
                gaps_min.append(round(max(0.0, (merged[idx + 1][0] - merged[idx][1]).total_seconds() / 60.0), 2))
            gaps_min.append(round(max(0.0, (dt_end - merged[-1][1]).total_seconds() / 60.0), 2))

        per_sat[sat] = {
            "passes_by_station": by_st,
            "total_passes": len(sat_wins),
            "total_contact_minutes": total_contact_min,
            "longest_gap_minutes_3_stations": max(gaps_min),
        }

    return {
        "window_start_utc": start_utc,
        "window_end_utc": end_utc,
        "elevation_mask_deg": ELEVATION_MASK_DEG,
        "boundary_rule": "Keep passes with AOS in [window_start_utc, window_end_utc); allow LOS up to +30 min past window_end_utc.",
        "total_windows": len(windows),
        "satellites": per_sat,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch-tle", action="store_true", help="Fetch fresh TLEs from CelesTrak into fleet.tle")
    ap.add_argument("--tle", default=DEFAULT_TLE_PATH)
    ap.add_argument("--out-csv", default=DEFAULT_CSV_PATH)
    ap.add_argument("--out-summary", default=DEFAULT_SUMMARY_PATH)
    args = ap.parse_args()

    if args.fetch_tle:
        fetch_fleet_tle(args.tle)

    sats = parse_tle_file(args.tle)
    sat_names = [s[1] for s in sats]
    wins = compute_windows(args.tle)

    with open(args.out_csv, "w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=["satellite", "station", "start_utc", "end_utc", "max_el_deg"])
        writer.writeheader()
        for w in wins:
            writer.writerow({k: w[k] for k in ["satellite", "station", "start_utc", "end_utc", "max_el_deg"]})

    summary = summarize_windows(wins, sat_names)
    with open(args.out_summary, "w", encoding="utf-8") as sf:
        json.dump(summary, sf, indent=2)

    print(f"Wrote {len(wins)} windows to {args.out_csv}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
