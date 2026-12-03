# System Architecture (`ARCHITECTURE.md`)

## 1. End-to-End Integration Data Flow

The Capstone integration runner (`capstone/integration/run_capstone.py`) connects the repository's independent tools through narrow, documented CSV and JSON files (`capstone/integration/INTERFACES.md`) and two thin adapters (`capstone/integration/adapters/`) without rewriting existing session code:

```text
[Stage 1: Stand-in TLE & Age Validation (REQ-C2)]
      │  standin_tle_config.json (provenance: stand-in_simulated)
      ▼
[Stage 2: Pass Window Propagation (predict_capstone_windows.py)]
      │  windows_capstone_simulated.csv (satellite,station,start_utc,end_utc,max_el_deg)
      ▼
[Stage 3: Conflict-Free Scheduling (adapters/scheduler_adapter.py -> fleet-scheduling/scheduler.py)]
      │  schedule_simulated.json (P3_best_value or P4a_margin_15s when tle_age_hours > 48.0)
      ▼
[Stage 4: Ground Network Execution (adapters/twin_adapter.py -> ground-network-twin/twin.py)]
      │  twin_passes_simulated.csv + twin_event_log_simulated.json
      ▼
[Stage 5: Priority Downlink Queue (downlink_budget.py, REQ-O2)]
      │  downlink_queue_simulated.json (0.50 MB/day housekeeping first, byte-exact payload resume)
      ▼
[Stage 6: Store-and-Forward Telemetry Trace (capstone/telemetry/make_data.py)]
      │  onboard_trace_simulated.csv -> pass_<id>_telemetry_delivered_simulated.csv (rows <= LOS)
      ▼
[Stage 7: Detector, Dashboard & Grounded Assistant (detector.py + status.py + client.py)]
      │  telemetry_analysis_simulated.json (ground_awareness_utc, domain isolation, warning escalation)
      ▼
[Stage 8: Fail-Closed Run Manifest (run_capstone.py)]
         manifest.json (written on both PASSED and FAILED runs)

```

---

## 2. Narrow File Interfaces (`capstone/integration/INTERFACES.md`)

| Stage | Producer | Artifact | Schema / Key Fields | Consumer |
| --- | --- | --- | --- | --- |
| 1 | `run_capstone.py` | `standin_tle_config.json` | `tle_name`, `tle_line1`, `tle_line2`, `tle_age_hours`, `stale_limit_hours` (`48.0`), `tle_stale`, `provenance` | Stage 2 & Stage 3 |
| 2 | `predict_capstone_windows.py` | `windows_capstone_simulated.csv` | `satellite,station,start_utc,end_utc,max_el_deg` (`10.0 deg` mask) | `scheduler_adapter.py` |
| 3 | `scheduler_adapter.py` | `schedule_simulated.json` | `strategy`, `tle_stale`, `safety_margin_s`, `served_count`, `dropped_count`, `total_contact_minutes`, `scheduled_windows` | `twin_adapter.py` |
| 4 | `twin_adapter.py` | `twin_passes_simulated.csv`, `twin_event_log_simulated.json` | `pass_id,window_id,satellite,station,start_utc,end_utc,state,usable_time_s,failure_reason` | Stage 5 & Stage 6 |
| 5 | `downlink_budget.py` | `downlink_queue_simulated.json` | `hk_delivered_mb`, `hk_backlog_mb`, `payload_delivered_mb`, `payload_backlog_mb`, `payload_dropped_mb`, `completed_images` | Stage 8 manifest |
| 6 | `run_capstone.py` + `make_data.py` | `onboard_trace_simulated.csv`, `pass_<id>_telemetry_delivered_simulated.csv` | 11-column `DATA_CONTRACT.md` (`timestamp_utc` .. `rssi_dbm`); delivered CSV truncated at pass LOS | Stage 7 |
| 7 | `detector.py` + `status.py` + `client.py` | `telemetry_analysis_simulated.json` | `detector_ran`, `flag_count`, `first_flag_utc`, `ground_awareness_utc`, `data_to_awareness_s`, `domain`, `dashboard_latest_row_level`, `dashboard_overall_level`, `assistant_no_key_summary` | Stage 8 manifest |
| 8 | `run_capstone.py` | `manifest.json` | `run_id`, `git_commit`, `seeds`, `stages` (`PASSED`/`FAILED`/`NOT_RUN`), `outcome`, `failed_stage`, `failure_reason` | Operator / Reviewer |

---

## 3. Component Boundaries ("What Each Component Must Never Do")

* **`satops-pipeline/` (Automated RF Capture & Decode Pipeline):** Must never trigger a capture when the system clock is unsynchronized (`check_clock_synced` requires both NTP active and synchronized), must never leave half-written JSON files behind (all state writes use atomic `.tmp` + `os.replace()`), and must never allow `satdump` to fetch live TLEs over the network during offline decoding (`--tle_update off`).
* **`fleet-scheduling/` & `ground-network-twin/` (Pass Scheduler & Network Twin):** Must never schedule overlapping passes on the same ground station antenna, must never silently drop a failed or interrupted pass without recording `failure_reason` (`STATION_OFFLINE_AT_AOS` or `STATION_OUTAGE_MID_PASS`) and preserving `completed + failed == scheduled`, and must never generate uplink telecommands.
* **`capstone/integration/downlink_budget.py` (Priority Downlink Queue):** Must never allocate pass downlink bytes to imaging payload before draining pending housekeeping telemetry (`0.50 MB/day` `placeholder`, `REQ-O2`), and must never evict housekeeping bytes when the `128.0 MB` (`placeholder`) payload buffer overflows.
* **`capstone/telemetry/` (`make_data.py` & `detector.py`):** `detector.py` must never read ground-truth fault key files (`key_seed_<seed>.json`), must never leak future post-LOS rows into ground analysis, and must never classify `ground_chain` frame-corruption bursts (`crc_ok = 0`) as `spacecraft` subsystem faults.
* **`telemetry-dashboard/` & Capstone Banner Escalation (`app.py`, `status.py`, `run_capstone.py`):** Must never display an all-green (`success`) system banner when the input file is empty, missing required columns, has unknown/stale data age, or contains unresolved detector flags in the delivered pass dump (`Session 15` rule).
* **`anomaly-assistant/` (`evidence.py`, `prompt.py`, `validate.py`, `client.py`):** Must never transmit API keys into git-tracked files or logs, must never execute untrusted text inside telemetry/command logs as instructions, and `validate.py` must never accept replies containing numbers absent from the evidence packet (`Rule 2`) or proposing spacecraft telecommands (`Rule 5`).
