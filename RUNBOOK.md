
# Operations Runbook (`RUNBOOK.md`)

## 1. Capstone End-to-End Integration Runner (`capstone/integration/run_capstone.py`)

### Starting a Run

From the repository root using the Python 3.11 virtual environment:

```bash
# Nominal 24-hour simulated run (RAAN=45.0 deg, TLE age 6.0 h, seed 11)
env -u ANTHROPIC_API_KEY .venv/bin/python capstone/integration/run_capstone.py \
  --run-id nominal_raan45_s11 \
  --out-dir capstone/integration/out \
  --raan-deg 45.0 \
  --tle-age-hours 6.0 \
  --telemetry-seed 11

# Fault-injected pass run (E5 spacecraft battery sag at onset step 100)
env -u ANTHROPIC_API_KEY .venv/bin/python capstone/integration/run_capstone.py \
  --run-id fault_e5_check \
  --out-dir /tmp/capstone_runs \
  --raan-deg 45.0 \
  --tle-age-hours 6.0 \
  --telemetry-seed 106 \
  --fault-run \
  --fault-family battery_voltage_sag \
  --onset-step 100

```

### Stopping a Run

`run_capstone.py` is a deterministic batch pipeline that completes in `~1 s` and writes no persistent daemon lock. If interrupted with `Ctrl+C` (`SIGINT`), re-run with the same `--run-id` to overwrite partial stage files cleanly.

### What a Failed Run Looks Like & What to Check First

1. **Exit code & stdout JSON:** `run_capstone.py` exits non-zero and prints `"outcome": "FAILED"`, `"failed_stage": "<stage_name>"`, and `"failure_reason": "<reason>"`.
2. **Audit manifest (`<out-dir>/<run-id>/manifest.json`):** Written even on failure (`E7`). Every stage after `failed_stage` is marked `"status": "NOT_RUN"`.
3. **First checks by stage:**
* `stage1_tle` failed: Verify `--tle-age-hours` is a finite number `>= 0` (`NaN`, negative, and `inf` fail closed).
* `stage2_windows` / `stage3_schedule` failed: Check `standin_tle_config.json` checksum/format and confirm `windows_capstone_simulated.csv` exists and is non-empty.
* `stage6_telemetry` failed: Confirm at least one `COMPLETED` pass in `twin_passes_simulated.csv` ends at least `10` minutes (`10` rows) after trace start (`00:00:00Z`).
* `stage7_detector_dashboard` failed: Check `pass_<id>_telemetry_delivered_simulated.csv` against the 11 columns in `capstone/telemetry/DATA_CONTRACT.md` and inspect `telemetry_analysis_simulated.json` (`dashboard_overall_level`, `domain`, `data_to_awareness_s`).



---

## 2. Automated Ground-Station Capture Pipeline (`satops-pipeline/`) — Linux Only

### Starting the Supervisor

Requires Ubuntu/Debian Linux (`fcntl.flock`, `timedatectl`, `rtl-sdr`, `satdump`):

```bash
# Dry-run verification (no SDR hardware required)
.venv/bin/python satops-pipeline/supervisor.py --dry-run --once

# Live unattended capture mode (prevent host sleep)
systemd-inhibit --what=sleep:idle --who="satops-pipeline" --why="Satellite pass capture" \
  .venv/bin/python satops-pipeline/supervisor.py

```

### Stopping the Supervisor Cleanly

Send `SIGINT` (`Ctrl+C`) or `SIGTERM` to `supervisor.py`. The supervisor catches `SIGINT`, aborts any active capture subprocess, releases `state/capture.lock` and `state/supervisor.lock`, and records the termination reason in `catalogue.jsonl` (`test_step6_supervisor.py::test_sigint_mid_wait_releases_lock`).

### What a Failed Pass Looks Like & What to Check First

1. **Master catalogue (`satops-pipeline/catalogue.jsonl`) & sidecars (`passes/<pass_id>/sidecar.json`):** Failed or skipped passes record an explicit reason code (`tle_stale`, `clock_unsynced`, `dongle_unavailable`, `insufficient_disk_space`, `capture_timeout`, `capture_nonzero_exit`, `decode_timeout`, `decoder_incomplete`).
2. **First checks:**
* Run `timedatectl status` to confirm `System clock synchronized: yes` and `NTP service: active`.
* Inspect `satops-pipeline/state/` for orphaned `inflight_*.json` files (automatically recovered on next supervisor start) and check `satops-pipeline/logs/pipeline.log` for the failing pass ID.
* Run `.venv/bin/python satops-pipeline/review_run.py` to audit pass coverage, duplicate catalogue entries, and leftover `.tmp` files.
