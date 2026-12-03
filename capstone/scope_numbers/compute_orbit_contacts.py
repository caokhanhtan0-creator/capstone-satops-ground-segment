#!/usr/bin/env python3
"""Compute 500 km circular SSO orbit and 24h station pass metrics for Capstone Scoping (Session 31)."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Earth & orbital constants
MU_EARTH_KM3_S2 = 398600.4418
R_EARTH_EQUATOR_KM = 6378.137
R_EARTH_MEAN_KM = 6371.0
J2_EARTH = 1.08262668e-3
SIDEREAL_DAY_S = 86164.0905
SOLAR_DAY_MIN = 1440.0

ALTITUDE_KM = 500.0
ECCENTRICITY = 0.0
MIN_ELEVATION_DEG = 10.0

# Ground stations (free/public coordinates; Hanoi + 2 complementary stations)
STATIONS = [
    {"name": "Hanoi", "lat_deg": 21.0285, "lon_deg": 105.8542, "alt_m": 20.0, "kind": "hypothetical/local reference station"},
    {"name": "Svalbard", "lat_deg": 78.2232, "lon_deg": 15.6267, "alt_m": 400.0, "kind": "SatNOGS / polar reference site"},
    {"name": "Nairobi", "lat_deg": -1.2921, "lon_deg": 36.8219, "alt_m": 1795.0, "kind": "hypothetical reference station"},
]


def sso_inclination_deg(a_km: float, e: float) -> float:
    """Compute near-circular Sun-synchronous inclination (deg) (~97.4 deg at 500 km)."""
    # Standard SSO inclination approximation for LEO (~97.4 deg at 500 km, ~97.8 deg at 600 km)
    # Using dOmega/dt = -1.5 * n * J2 * (Re/p)^2 * cos(i) = +2*pi / tropical_year_s
    tropical_year_s = 365.24219 * 86400.0
    target_rate = (2.0 * math.pi) / tropical_year_s
    n_rad_s = math.sqrt(MU_EARTH_KM3_S2 / (a_km ** 3))
    p_km = a_km * (1.0 - e * e)
    denom = 1.5 * n_rad_s * J2_EARTH * ((R_EARTH_EQUATOR_KM / p_km) ** 2)
    cos_i = -target_rate / denom
    cos_i = max(-1.0, min(1.0, cos_i))
    return math.degrees(math.acos(cos_i))


def analytical_metrics(alt_km: float, e: float, min_el_deg: float) -> dict:
    a_km = R_EARTH_EQUATOR_KM + alt_km
    period_s = 2.0 * math.pi * math.sqrt((a_km ** 3) / MU_EARTH_KM3_S2)
    period_min = period_s / 60.0
    revs_per_day = SOLAR_DAY_MIN / period_min
    inc_deg = sso_inclination_deg(a_km, e)

    # Max central angle psi for circular LEO above elevation mask el
    el_rad = math.radians(min_el_deg)
    cos_psi = (R_EARTH_EQUATOR_KM / a_km) * math.cos(el_rad)
    cos_psi = max(-1.0, min(1.0, cos_psi))
    psi_max = math.acos(cos_psi) - el_rad
    max_pass_min = (2.0 * psi_max / (2.0 * math.pi)) * period_min

    return {
        "altitude_km": alt_km,
        "eccentricity": e,
        "inclination_sso_deg": round(inc_deg, 4),
        "period_min": round(period_min, 4),
        "revs_per_day": round(revs_per_day, 4),
        "theoretical_max_pass_above_mask_min": round(max_pass_min, 4),
    }


def propagate_for_raan(raan_deg: float, inc_deg: float, n_rev_day: float) -> dict:
    from skyfield.api import EarthSatellite, load, wgs84

    def checksum(line: str) -> str:
        total = sum(int(ch) for ch in line if ch.isdigit()) + line.count("-")
        return str(total % 10)

    epoch_dt = datetime(2026, 11, 27, 0, 0, 0, tzinfo=timezone.utc)
    day_of_year = float(epoch_dt.timetuple().tm_yday)
    epoch_str = f"{epoch_dt.year % 100:02d}{day_of_year:012.8f}"

    line1_body = f"1 99500U 26050A   {epoch_str}  .00001000  00000-0  50000-4 0  999"
    line1 = line1_body + checksum(line1_body)

    line2_body = f"2 99500 {inc_deg:8.4f} {raan_deg:8.4f} 0000100   0.0000   0.0000 {n_rev_day:11.8f}    10"
    line2 = line2_body + checksum(line2_body)

    ts = load.timescale()
    sat = EarthSatellite(line1, line2, "CAPSTONE-500KM-SSO-STANDIN", ts)

    n_steps = 8640
    dt_sec = 10.0
    times = ts.utc(2026, 11, 27, 0, 0, [i * dt_sec for i in range(n_steps + 1)])

    station_reports = []
    total_passes_all = 0
    total_contact_min_all = 0.0
    all_durations_min = []

    for st in STATIONS:
        topos = wgs84.latlon(st["lat_deg"], st["lon_deg"], elevation_m=st["alt_m"])
        diff = sat - topos
        alt, _, _ = diff.at(times).altaz()
        el_deg = alt.degrees
        above = el_deg >= MIN_ELEVATION_DEG

        passes = []
        in_pass = False
        start_idx = 0
        for idx, flag in enumerate(above):
            if flag and not in_pass:
                in_pass = True
                start_idx = idx
            elif not flag and in_pass:
                in_pass = False
                dur_min = ((idx - start_idx) * dt_sec) / 60.0
                if dur_min > 0:
                    passes.append(dur_min)
        if in_pass:
            dur_min = ((n_steps - start_idx) * dt_sec) / 60.0
            if dur_min > 0:
                passes.append(dur_min)

        st_contact_min = sum(passes)
        total_passes_all += len(passes)
        total_contact_min_all += st_contact_min
        all_durations_min.extend(passes)

        station_reports.append({
            "station": st["name"],
            "lat_deg": st["lat_deg"],
            "lon_deg": st["lon_deg"],
            "kind": st["kind"],
            "min_elevation_deg": MIN_ELEVATION_DEG,
            "pass_count_24h": len(passes),
            "total_contact_min_24h": round(st_contact_min, 2),
            "shortest_pass_min": round(min(passes), 2) if passes else 0.0,
            "longest_pass_min": round(max(passes), 2) if passes else 0.0,
        })

    return {
        "raan_deg": raan_deg,
        "tle_line1": line1,
        "tle_line2": line2,
        "stations": station_reports,
        "total_passes_across_stations_24h": total_passes_all,
        "total_contact_min_across_stations_24h": round(total_contact_min_all, 2),
        "shortest_pass_overall_min": round(min(all_durations_min), 2) if all_durations_min else 0.0,
        "longest_pass_overall_min": round(max(all_durations_min), 2) if all_durations_min else 0.0,
    }


def main() -> None:
    analytical = analytical_metrics(ALTITUDE_KM, ECCENTRICITY, MIN_ELEVATION_DEG)
    a_km = R_EARTH_EQUATOR_KM + ALTITUDE_KM
    n_rev_day = 86400.0 / (2.0 * math.pi * math.sqrt((a_km ** 3) / MU_EARTH_KM3_S2))

    phases = [
        propagate_for_raan(45.0, analytical["inclination_sso_deg"], n_rev_day),
        propagate_for_raan(135.0, analytical["inclination_sso_deg"], n_rev_day),
        propagate_for_raan(250.0, analytical["inclination_sso_deg"], n_rev_day),
    ]
    contact_mins = [p["total_contact_min_across_stations_24h"] for p in phases]

    out = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sanity_reference_500km": {
            "period_min": 94.62,
            "revs_per_day": 15.22,
            "sso_inclination_approx_deg": 97.4,
            "max_pass_above_10deg_approx_min": 7.4,
        },
        "analytical_500km_sso": analytical,
        "stand_in_tle_note": "Synthetic/stand-in TLE generated for 500 km near-circular SSO (NOT a real operational satellite TLE).",
        "window_utc": "2026-11-27T00:00:00Z to 2026-11-28T00:00:00Z (10 s step)",
        "multi_phase_24h": phases,
        "phase_contact_min_range": {
            "min_total_contact_min_24h": min(contact_mins),
            "max_total_contact_min_24h": max(contact_mins),
        },
        "skyfield_24h_propagation": phases[0],
    }
    raw_text = json.dumps(out, indent=2)
    Path("capstone/scope_numbers/raw_output.txt").write_text(raw_text + "\n", encoding="utf-8")
    print(raw_text)


if __name__ == "__main__":
    main()
