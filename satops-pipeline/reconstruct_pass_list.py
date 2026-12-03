"""Rebuild the pass list for a run window from a saved TLE file, using the same prediction
and selection code as plan.py. Use this only when no pass list was saved before the run;
the output is marked as reconstructed and must be described that way in the report.

  python3 reconstruct_pass_list.py --config config/config.example.json \
      --tle evidence/tle_2026-11-19.txt --start 2026-11-19T17:08:06Z --end 2026-11-21T17:08:06Z \
      --out evidence/unattended_run_1/expected_passes_reconstructed.json
"""
import json, argparse
from datetime import datetime, timezone
from plan import predict_passes, classify_and_resolve


def read_tle_file(path):
    lines = [l.rstrip() for l in open(path) if l.strip()]
    blocks = {}
    for i in range(len(lines) - 2):
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            blocks[int(lines[i + 1][2:7])] = [lines[i], lines[i + 1], lines[i + 2]]
    return blocks


def reconstruct(cfg, tle_path, start, end):
    blocks = read_tle_file(tle_path)
    sat_blocks = [(s, blocks[s["norad_id"]]) for s in cfg["satellites"] if s["norad_id"] in blocks]
    passes = classify_and_resolve(predict_passes(cfg, sat_blocks, start, end), cfg["scheduling"])
    return {"reconstructed": True, "tle_file": tle_path,
            "note": "Rebuilt after the run from this TLE file; the live plan used TLEs refreshed every few hours, so AOS times can differ by seconds.",
            "window_utc": [start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ")],
            "passes": passes}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--tle", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    p = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    out = reconstruct(json.load(open(a.config)), a.tle, p(a.start), p(a.end))
    json.dump(out, open(a.out, "w"), indent=2)
    for q in out["passes"]:
        print(f"{q['status']:9} {q['satellite']:12} AOS {q['aos_utc']}  max el {q['max_elevation_deg']:5.1f}  {q.get('skip_reason') or ''}")


if __name__ == "__main__":
    main()
