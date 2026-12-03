#!/usr/bin/env python3
"""Evaluate simulated telemetry runs against external answer keys, write a CSV and check REQ-A1/REQ-A2.

Scoring rules (r1):
  * normal run      : every flag is a false alarm.
  * benign decoy    : every flag is a false alarm; the run is NEVER counted as 'detected'.
  * injected fault  : flags before onset are false alarms; the first flag at or after onset gives the latency.
  * a run with an error is reported, never dropped.
Exit code 1 with --strict when REQ-A1 (latency <= 900 s, no misses) or REQ-A2 (<= 1 false alarm per run) fails.

Examples (repository root):
  python capstone/telemetry/run_evaluation.py --split dev --out-csv capstone/telemetry/dev_results.csv --strict
  python capstone/telemetry/run_evaluation.py --split holdout --seeds 401 402 --data-dir /tmp/h --out-csv /tmp/h.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from capstone.telemetry.detector import detect_telemetry  # noqa: E402
from capstone.telemetry.make_data import DEV_CASES, DEV_FILE  # noqa: E402

MAX_LATENCY_S = 900
MAX_FALSE_ALARMS = 1
FIELDNAMES = [
    "split", "mode", "case", "seed", "fault_family", "domain",
    "true_onset_utc", "first_flag_utc", "latency_sec", "first_reasons",
    "triggered_by", "detected", "false_alarms", "false_alarm_reasons", "total_flags", "data_type",
]


def _parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def score_case(label, split, mode, key, flags) -> dict:
    family = key["fault_family"]
    onset_str = key.get("true_onset_utc")
    row = {
        "split": split, "mode": mode, "case": label, "seed": key["seed"], "fault_family": family,
        "domain": "none", "true_onset_utc": onset_str or "", "first_flag_utc": "", "latency_sec": "",
        "first_reasons": "", "triggered_by": "none", "detected": "", "false_alarms": 0,
        "false_alarm_reasons": "", "total_flags": len(flags), "data_type": "simulated",
    }
    if onset_str is None or family == "benign_mode_change":
        # normal run or decoy: nothing should be flagged at all
        row["false_alarms"] = len(flags)
        row["false_alarm_reasons"] = ";".join(f"{k}={v}" for k, v in Counter(r for f in flags for r in f["reasons"]).items())
        row["detected"] = "n/a (decoy)" if family == "benign_mode_change" else ""
        return row
    onset = _parse_iso(onset_str)
    pre = [f for f in flags if _parse_iso(f["timestamp_utc"]) < onset]
    post = [f for f in flags if _parse_iso(f["timestamp_utc"]) >= onset]
    first = post[0] if post else None
    row["false_alarms"] = len(pre)
    row["false_alarm_reasons"] = ";".join(f"{k}={v}" for k, v in Counter(r for f in pre for r in f["reasons"]).items())
    row["detected"] = "yes" if first else "no"
    if first:
        origins = set(first.get("rule_origins", {}).values())
        row["first_flag_utc"] = first["timestamp_utc"]
        row["latency_sec"] = int((_parse_iso(first["timestamp_utc"]) - onset).total_seconds())
        row["first_reasons"] = ";".join(first["reasons"])
        row["domain"] = first["domain"]
        row["triggered_by"] = "extended_rule" if "extended_rule" in origins else "range_check"
    return row


def check_requirements(rows: list[dict]) -> list[str]:
    problems = []
    for r in rows:
        fam = r["fault_family"]
        if r["false_alarms"] > MAX_FALSE_ALARMS:
            problems.append(f"REQ-A2 FAIL {r['case']}: {r['false_alarms']} false alarms ({r['false_alarm_reasons']})")
        if fam not in ("none", "benign_mode_change"):
            if r["detected"] != "yes":
                problems.append(f"REQ-A1 FAIL {r['case']} ({fam}): missed")
            elif r["latency_sec"] > MAX_LATENCY_S:
                problems.append(f"REQ-A1 FAIL {r['case']} ({fam}): latency {r['latency_sec']} s > {MAX_LATENCY_S} s")
    return problems


def evaluate(split, cases, limits, thresholds, mode, out_csv) -> list[dict]:
    rows = []
    for label, csv_path, key_path in cases:
        key = json.loads(Path(key_path).read_text(encoding="utf-8"))
        flags = detect_telemetry(csv_path, limits, thresholds, mode=mode)
        rows.append(score_case(label, split, mode, key, flags))
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES)
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> None:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="Run telemetry anomaly evaluation.")
    ap.add_argument("--split", choices=["dev", "holdout"], required=True)
    ap.add_argument("--mode", choices=["basic", "extended"], default="extended")
    ap.add_argument("--seeds", type=int, nargs="+", help="default for --split dev: the recorded dev set")
    ap.add_argument("--out-csv", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path, default=here / "sim_data")
    ap.add_argument("--key-dir", type=Path, default=Path("/tmp/capstone_telemetry_keys"))
    ap.add_argument("--strict", action="store_true", help="exit 1 if REQ-A1/REQ-A2 fail")
    a = ap.parse_args()

    if a.seeds is None:
        if a.split != "dev":
            ap.error("--seeds is required for --split holdout")
        a.seeds = [c[0] for c in DEV_CASES]
    cases = []
    for s in a.seeds:
        if a.split == "dev":
            name = DEV_FILE.get(s, f"dev_seed{s}.csv")
            label = "normal_11" if s == 11 else f"dev_{s}"
        else:
            name, label = f"holdout_seed{s}.csv", f"holdout_{s}"
        cases.append((label, a.data_dir / name, a.key_dir / f"key_seed_{s}.json"))

    rows = evaluate(a.split, cases, here / "limits.json", here / "thresholds.json", a.mode, a.out_csv)
    for r in rows:
        print(f"{r['case']:<14} {r['fault_family']:<26} detected={r['detected']:<12} lat={r['latency_sec']!s:<5} "
              f"false_alarms={r['false_alarms']} {r['false_alarm_reasons']}")
    problems = check_requirements(rows)
    print("\nREQ-A1/REQ-A2:", "PASS" if not problems else f"FAIL ({len(problems)})")
    for p in problems:
        print("  ", p)
    if a.strict and problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
