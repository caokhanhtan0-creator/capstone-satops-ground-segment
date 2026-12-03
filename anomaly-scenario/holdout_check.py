#!/usr/bin/env python3
"""
Session 20 hold-out check: does the Stage 1 detector setup (relearn_baseline.py
+ health-monitoring/health_check.py + thresholds.json) work on scenarios it
was NOT tuned on?

Generates N fresh scenarios with make_scenario.py in a throwaway directory
(HOME is redirected so ~/satops-scenario-key is NOT touched), reads each
scenario's key.json, relearns a baseline from the pre-onset rows, runs the
detector on that scenario's stage1.csv and reports, per fault family:
  - detected: any flag on a post-onset row on a channel the fault affects
  - latency in minutes (first such flag - onset)
  - false alarms: flags before onset (any channel)

CAVEAT: the clean baseline window is taken from key.json's onset, which a real
operator would not know. This measures the detector, not the whole workflow.
Usage: python3.11 anomaly-scenario/holdout_check.py [N]
"""
import contextlib, io, json, os, sys, tempfile
from collections import defaultdict
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "health-monitoring"))
sys.path.insert(0, str(HERE))
import health_check          # noqa: E402
import relearn_baseline      # noqa: E402
import make_scenario         # noqa: E402

AFFECTED = {
    "battery_degradation": {"batt_v"},
    "solar_attitude_fault": {"solar_current_a", "attitude_rate_dps"},
    "stuck_on_load": {"bus_current_a", "temp_battery_c"},
    "sensor_bias": {"temp_battery_c"},
    "ground_chain_fault": {"rx_snr_db", "frames_crc_fail"},
}

def one_run(tmp, thresh):
    home = Path(tmp) / "home"
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)
    cwd = os.getcwd()
    os.chdir(tmp)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            make_scenario.generate_scenario()
    finally:
        os.chdir(cwd)
    key = json.loads((home / "satops-scenario-key" / "key.json").read_text())
    s1 = Path(tmp) / "anomaly-scenario" / "stages" / "stage1.csv"
    onset = min(int(key["onset_minute"]), 360)
    bpath = Path(tmp) / "b.json"
    with contextlib.redirect_stdout(io.StringIO()):
        relearn_baseline.relearn_baseline(onset, bpath, stage1_path=s1)
    df = pd.read_csv(s1)
    flags = health_check.run_health_checks(df, json.loads(bpath.read_text()), thresh)
    return key, df, flags

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    thresh = json.loads((ROOT / "health-monitoring" / "thresholds.json").read_text())
    res = defaultdict(list)
    skipped = 0
    for _ in range(n):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                key, df, flags = one_run(tmp, thresh)
            except ValueError as e:      # e.g. guard rejects the window
                skipped += 1
                print("skipped:", e)
                continue
        onset = pd.Timestamp(key["onset_timestamp"])
        fam = key["fault_family"]
        if flags is None or flags.empty:
            ts = pd.Series([], dtype="datetime64[ns]"); ch = pd.Series([], dtype=str)
        else:
            ts = pd.to_datetime(flags["timestamp"]); ch = flags["channel"]
        hit = ts[(ts >= onset) & ch.isin(AFFECTED[fam])]
        fa = int((ts < onset).sum())
        lat = int((hit.min() - onset).total_seconds() // 60) if len(hit) else None
        res[fam].append((lat, fa, onset.hour * 60 + onset.minute))
    print(f"\n{'family':<22}{'runs':>5}{'detected':>10}{'median latency (min)':>22}{'runs w/ false alarms':>22}")
    for fam in AFFECTED:
        r = res.get(fam, [])
        if not r:
            print(f"{fam:<22}{0:>5}"); continue
        lats = sorted(x[0] for x in r if x[0] is not None)
        med = lats[len(lats)//2] if lats else "-"
        print(f"{fam:<22}{len(r):>5}{len(lats):>10}{str(med):>22}{sum(1 for x in r if x[1]>0):>22}")
    print(f"\nTotal runs: {sum(len(v) for v in res.values())}, skipped: {skipped}")

if __name__ == "__main__":
    main()
