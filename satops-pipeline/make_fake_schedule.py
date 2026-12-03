"""TEST ONLY: write a schedule with short fake passes starting soon, for hardening tests.
Use it with: supervisor.py --fake-schedule <file>. Never put the file in state/.

  python3 make_fake_schedule.py --out /tmp/h7.json --start-in 120 --duration 30 --count 2 --gap 15
"""
import json, argparse
from datetime import datetime, timezone, timedelta


def make(start_in_s, duration_s, count=1, gap_s=60, satellite="METEOR-M2 3", norad_id=57166,
         frequency_hz=137900000, pipeline_id="meteor_m2-x_lrpt", prefix="HTEST", now=None):
    now = now or datetime.now(timezone.utc)
    passes, aos = [], now + timedelta(seconds=start_in_s)
    for i in range(count):
        los = aos + timedelta(seconds=duration_s)
        passes.append({
            "pass_id": f"{prefix}{i + 1}_{aos.strftime('%Y%m%dT%H%M%SZ')}", "satellite": satellite,
            "norad_id": norad_id, "frequency_hz": frequency_hz, "pipeline_id": pipeline_id,
            "aos_utc": aos.strftime("%Y-%m-%dT%H:%M:%SZ"), "los_utc": los.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "max_elevation_deg": 45.0, "status": "SCHEDULED", "skip_reason": None,
        })
        aos = los + timedelta(seconds=gap_s)
    return {"generated_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "plan_error": None, "passes": passes}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--start-in", type=int, default=120, help="seconds from now to the first AOS")
    ap.add_argument("--duration", type=int, default=30)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--gap", type=int, default=60, help="seconds from one LOS to the next AOS")
    ap.add_argument("--prefix", default="HTEST")
    a = ap.parse_args()
    s = make(a.start_in, a.duration, a.count, a.gap, prefix=a.prefix)
    json.dump(s, open(a.out, "w"), indent=2)
    for p in s["passes"]:
        print(p["pass_id"], p["aos_utc"], "->", p["los_utc"])
