#!/usr/bin/env python3
"""Stage 2: Predict 24-hour ground station pass windows for the stand-in Capstone TLE.

Produces CSV files with header: satellite,station,start_utc,end_utc,max_el_deg
matching the narrow interface expected by fleet-scheduling/scheduler.py and
ground-network-twin/twin.py without reusing the Session 28 fleet windows.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MU_EARTH_KM3_S2 = 398600.4418
R_EARTH_EQUATOR_KM = 6378.137
J2_EARTH = 1.08262668e-3
SOLAR_DAY_MIN = 1440.0

DEFAULT_ALTITUDE_KM = 500.0
DEFAULT_ECCENTRICITY = 0.0
DEFAULT_MIN_ELEVATION_DEG = 10.0
DEFAULT_STALE_LIMIT_HOURS = 48.0
DEFAULT_WINDOW_START_UTC = "2026-11-27T00:00:00Z"
DEFAULT_STEP_S = 10.0
DEFAULT_DURATION_S = 86400.0

STATIONS = [
    {"name": "Hanoi", "lat_deg": 21.0285, "lon_deg": 105.8542, "alt_m": 20.0},
    {"name": "Svalbard", "lat_deg": 78.2232, "lon_deg": 15.6267, "alt_m": 400.0},
    {"name": "Nairobi", "lat_deg": -1.2921, "lon_deg": 36.8219, "alt_m": 1795.0},
]

CSV_FIELDS = ["satellite", "station", "start_utc", "end_utc", "max_el_deg"]


def compute_tle_checksum(line_body: str) -> str:
    total = sum(int(ch) for ch in line_body if ch.isdigit()) + line_body.count("-")
    return str(total % 10)


def validate_tle_lines(line1: str, line2: str) -> None:
    l1 = line1.strip()
    l2 = line2.strip()
    if len(l1) != 69 or not l1.startswith("1 "):
        raise ValueError(f"Invalid TLE line 1 format (len={len(l1)}): {l1!r}")
    if len(l2) not in (69, 70) or not l2.startswith("2 "):
        raise ValueError(f"Invalid TLE line 2 format (len={len(l2)}): {l2!r}")
    if compute_tle_checksum(l1[:-1]) != l1[-1]:
        raise ValueError(f"TLE line 1 checksum mismatch: {l1!r}")
    if compute_tle_checksum(l2[:-1]) != l2[-1]:
        raise ValueError(f"TLE line 2 checksum mismatch: {l2!r}")


def sso_inclination_deg(a_km: float, e: float) -> float:
    tropical_year_s = 365.24219 * 86400.0
    target_rate = (2.0 * math.pi) / tropical_year_s
    n_rad_s = math.sqrt(MU_EARTH_KM3_S2 / (a_km ** 3))
    p_km = a_km * (1.0 - e * e)
    denom = 1.5 * n_rad_s * J2_EARTH * ((R_EARTH_EQUATOR_KM / p_km) ** 2)
    cos_i = max(-1.0, min(1.0, -target_rate / denom))
    return math.degrees(math.acos(cos_i))


def build_standin_tle(
    raan_deg: float = 45.0,
    altitude_km: float = DEFAULT_ALTITUDE_KM,
    eccentricity: float = DEFAULT_ECCENTRICITY,
    epoch_utc: str = DEFAULT_WINDOW_START_UTC,
    tle_name: str = "CAPSTONE-500KM-SSO-STANDIN",
    tle_age_hours: float = 6.0,
    stale_limit_hours: float = DEFAULT_STALE_LIMIT_HOURS,
) -> dict[str, Any]:
    a_km = R_EARTH_EQUATOR_KM + altitude_km
    n_rev_day = 86400.0 / (2.0 * math.pi * math.sqrt((a_km ** 3) / MU_EARTH_KM3_S2))
    inc_deg = round(sso_inclination_deg(a_km, eccentricity), 4)

    epoch_dt = datetime.fromisoformat(epoch_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
    day_of_year = float(epoch_dt.timetuple().tm_yday) + (
        epoch_dt.hour * 3600 + epoch_dt.minute * 60 + epoch_dt.second
    ) / 86400.0
    epoch_str = f"{epoch_dt.year % 100:02d}{day_of_year:012.8f}"

    line1_body = f"1 99500U 26050A   {epoch_str}  .00001000  00000-0  50000-4 0  999"
    line1 = line1_body + compute_tle_checksum(line1_body)

    line2_body = f"2 99500 {inc_deg:8.4f} {raan_deg:8.4f} 0000100   0.0000   0.0000 {n_rev_day:11.8f}    10"
    line2 = line2_body + compute_tle_checksum(line2_body)

    end_dt = epoch_dt + timedelta(seconds=DEFAULT_DURATION_S)
    return {
        "tle_name": tle_name,
        "tle_line1": line1,
        "tle_line2": line2,
        "raan_deg": float(raan_deg),
        "epoch_utc": epoch_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_start_utc": epoch_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_end_utc": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "step_s": int(DEFAULT_STEP_S),
        "min_elevation_deg": float(DEFAULT_MIN_ELEVATION_DEG),
        "tle_age_hours": float(tle_age_hours),
        "stale_limit_hours": float(stale_limit_hours),
        "provenance": "stand-in_simulated",
    }


def predict_windows(
    tle_config: dict[str, Any],
    out_csv: Path,
    stations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    from skyfield.api import EarthSatellite, load, wgs84

    tle_name = str(tle_config.get("tle_name", "CAPSTONE-500KM-SSO-STANDIN"))
    line1 = str(tle_config["tle_line1"])
    line2 = str(tle_config["tle_line2"])
    validate_tle_lines(line1, line2)

    min_el_deg = float(tle_config.get("min_elevation_deg", DEFAULT_MIN_ELEVATION_DEG))
    step_s = float(tle_config.get("step_s", DEFAULT_STEP_S))
    if step_s <= 0:
        raise ValueError(f"step_s must be positive, got {step_s}")

    start_dt = datetime.fromisoformat(
        str(tle_config.get("window_start_utc", DEFAULT_WINDOW_START_UTC)).replace("Z", "+00:00")
    ).astimezone(timezone.utc)
    end_dt = datetime.fromisoformat(
        str(tle_config.get("window_end_utc", "2026-11-28T00:00:00Z")).replace("Z", "+00:00")
    ).astimezone(timezone.utc)
    total_s = (end_dt - start_dt).total_seconds()
    if total_s <= 0:
        raise ValueError("window_end_utc must be after window_start_utc")

    tle_age_h = float(tle_config.get("tle_age_hours", 0.0))
    stale_limit_h = float(tle_config.get("stale_limit_hours", DEFAULT_STALE_LIMIT_HOURS))
    tle_stale = tle_age_h > stale_limit_h

    n_steps = int(round(total_s / step_s))
    ts = load.timescale()
    sat = EarthSatellite(line1, line2, tle_name, ts)
    times = ts.utc(
        start_dt.year,
        start_dt.month,
        start_dt.day,
        start_dt.hour,
        start_dt.minute,
        [start_dt.second + i * step_s for i in range(n_steps + 1)],
    )

    station_list = STATIONS if stations is None else stations
    rows: list[dict[str, Any]] = []
    per_station_counts: dict[str, int] = {}
    per_station_min: dict[str, float] = {}

    for st in station_list:
        topos = wgs84.latlon(st["lat_deg"], st["lon_deg"], elevation_m=st["alt_m"])
        alt, _, _ = (sat - topos).at(times).altaz()
        el_deg = alt.degrees
        above = el_deg >= min_el_deg

        st_passes = 0
        st_contact_min = 0.0
        in_pass = False
        start_idx = 0

        for idx, flag in enumerate(above):
            if flag and not in_pass:
                in_pass = True
                start_idx = idx
            elif not flag and in_pass:
                in_pass = False
                dur_s = (idx - start_idx) * step_s
                if dur_s > 0:
                    p_start = start_dt + timedelta(seconds=start_idx * step_s)
                    p_end = start_dt + timedelta(seconds=idx * step_s)
                    peak_el = float(max(el_deg[start_idx:idx]))
                    rows.append({
                        "satellite": tle_name,
                        "station": st["name"],
                        "start_utc": p_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "end_utc": p_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "max_el_deg": f"{peak_el:.2f}",
                    })
                    st_passes += 1
                    st_contact_min += dur_s / 60.0

        if in_pass:
            dur_s = (n_steps - start_idx) * step_s
            if dur_s > 0:
                p_start = start_dt + timedelta(seconds=start_idx * step_s)
                p_end = start_dt + timedelta(seconds=n_steps * step_s)
                peak_el = float(max(el_deg[start_idx : n_steps + 1]))
                rows.append({
                    "satellite": tle_name,
                    "station": st["name"],
                    "start_utc": p_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "end_utc": p_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "max_el_deg": f"{peak_el:.2f}",
                })
                st_passes += 1
                st_contact_min += dur_s / 60.0

        per_station_counts[st["name"]] = st_passes
        per_station_min[st["name"]] = round(st_contact_min, 2)

    rows.sort(key=lambda r: (r["start_utc"], r["station"]))

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    total_contact_min = round(sum(per_station_min.values()), 2)
    return {
        "tle_name": tle_name,
        "raan_deg": tle_config.get("raan_deg"),
        "tle_age_hours": tle_age_h,
        "stale_limit_hours": stale_limit_h,
        "tle_stale": tle_stale,
        "recommended_margin_s": 15.0 if tle_stale else 0.0,
        "total_passes": len(rows),
        "total_contact_min": total_contact_min,
        "per_station_passes": per_station_counts,
        "per_station_contact_min": per_station_min,
        "out_csv": str(out_csv),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Predict Capstone pass windows from stand-in TLE.")
    ap.add_argument("--config-json", type=Path, help="Optional JSON file matching standin_tle_config.json schema")
    ap.add_argument("--raan-deg", type=float, default=45.0)
    ap.add_argument("--tle-age-hours", type=float, default=6.0)
    ap.add_argument("--out-csv", type=Path, default=Path("capstone/integration/windows_capstone.csv"))
    args = ap.parse_args()

    if args.config_json is not None:
        cfg = json.loads(args.config_json.read_text(encoding="utf-8"))
    else:
        cfg = build_standin_tle(raan_deg=args.raan_deg, tle_age_hours=args.tle_age_hours)

    summary = predict_windows(cfg, args.out_csv)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
