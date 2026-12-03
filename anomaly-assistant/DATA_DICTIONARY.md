# Data Dictionary — Telemetry Anomaly Assistant (`anomaly-assistant/`)

Inventory of repository files, formats, fields, units, provenance (`measured` / `placeholder` / `generated`), and items needing clarification (`[UNCLEAR]`) across `health-monitoring/`, `telemetry-dashboard/`, `anomaly-scenario/`, and `satops-pipeline/`.

---

## 1. Telemetry Datasets & Ground Truth (`health-monitoring/`)

### 1.1 `health-monitoring/normal.csv` & `health-monitoring/anomalous.csv`
- **Format:** CSV with header row (`1`-minute cadence in sampled rows).
- **Provenance:** `generated` by `health-monitoring/make_data.py` (`generate_base_simulation(seed=25, start_time="2026-10-09 00:00:00")`) and fault-injection scripts; `anomalous.csv` contains injected anomalies (`spike`, `step_change`, `slow_drift`, etc.) checked against `answer_key.csv`.
- **Fields & Units:**
  - `timestamp` (string / ISO-like UTC `YYYY-MM-DD HH:MM:SS`): sample timestamp (`generated`).
  - `eclipse_predicted` (int `0` or `1`): predicted eclipse indicator (`1` = in eclipse, `0` = sunlit) (`generated`).
  - `batt_v` (float, `V`): bus/battery voltage (`generated` — note: nominal values around `~7.9 V` in `normal.csv` and `baseline.json` differ from single-cell `3.70–4.20 V` in `telemetry-dashboard/limits.json` -> `[UNCLEAR: bus vs. single-cell voltage convention across files]`).
  - `solar_current_a` (float, `A`): solar array current (`generated`).
  - `temp_panel_c` (float, `°C`): solar panel temperature (`generated`).
  - `temp_battery_c` (float, `°C`): battery temperature (`generated`).
  - `bus_current_a` (float, `A`): spacecraft bus current (`generated`).
  - `uptime_s` (int/float, `s`): elapsed spacecraft uptime counter (`generated`).
  - `reset_count` (int): cumulative OBC reset counter (`generated`).
  - `mode` (string): operating mode label such as `NOMINAL` or `COMMANDED_PASS` (`generated`).

### 1.2 `health-monitoring/answer_key.csv`
- **Format:** CSV (`event_id,type,start_time,end_time,channel,is_real_anomaly`).
- **Provenance:** `generated` alongside synthetic anomaly datasets for evaluation (`evaluate.py`); must never be tuned on during detector or assistant development.
- **Fields:** `event_id` (int), `type` (string, e.g., `spike`, `step_change`, `slow_drift`), `start_time` / `end_time` (timestamp strings), `channel` (column name), `is_real_anomaly` (boolean string).

### 1.3 `health-monitoring/baseline.json` & `health-monitoring/thresholds.json`
- **Format:** JSON dictionaries consumed by `health_check.py` (`load_config()`, `run_health_checks(df, base, thresh)`).
- **Provenance:** `generated` from baseline simulation (`baseline.py`) and configured detector parameters (`thresholds.json`).
- **Key Fields (`baseline.json`):** per-channel `global_mean`, `global_std`, `median`, `mad`, and `orbit_profile` keyed by orbit phase minute (`0..94` for a `95`-minute period).
- **Key Fields (`thresholds.json`):** `zscore_k` (`3.5`), `persistence_samples` (`3`), `spike_threshold` (`10.0`), `flatline_window` (`10`), `flatline_std_threshold` (`0.001`), `uptime_tolerance_s` (`5`), `expected_modes` (`["NOMINAL", "COMMANDED_PASS"]`), `attitude_step_dps` (`0.03`), `attitude_ref_window` (`30`), `solar_peak_ratio` (`0.85`), `solar_min_orbit_rows` (`80`).

---

## 2. Dashboard Telemetry & Limits (`telemetry-dashboard/`)

### 2.1 `telemetry-dashboard/telemetry.csv`
- **Format:** CSV (`timestamp,callsign,vbat_v,obc_temp_c,uptime_s,reset_count`).
- **Provenance:** `generated` / sample snapshot (`generate_test_data.py` or test fixtures under `telemetry-dashboard/test_data/`); sample row shows `unknown` timestamp and `ROBUSTA-1U FX6FRB` callsign (`[UNCLEAR: whether callsign is a sample placeholder vs. target satellite]`).
- **Fields & Units:** `timestamp` (string, may be `unknown`), `callsign` (string), `vbat_v` (float, `V`), `obc_temp_c` (float, `°C`), `uptime_s` (int, `s`), `reset_count` (int, `count`).

### 2.2 `telemetry-dashboard/limits.json`
- **Format:** JSON mapping channel name to range & provenance metadata.
- **Provenance:** `placeholder` (`"source": "placeholder"` on all four channels: `reset_count`, `vbat_v`, `uptime_s`, `obc_temp_c`), explicitly noting pending official ICD / OBC / thermal datasheet verification.
- **Fields & Units:** `unit`, `nominal_low`, `nominal_high`, `outer_low`, `outer_high`, `source`, `note`.

---

## 3. Scenario & Ground-Chain Files (`anomaly-scenario/`)

### 3.1 `anomaly-scenario/stages/stage1.csv` & `anomaly-scenario/stages/command_log_stage1.csv`
- **Format:** CSV files for scenario stage 1.
- **Provenance:** `generated` by scenario generator scripts (`make_scenario.py` / stage 1 scenario data).
- **`stage1.csv` fields & units:** `timestamp`, `batt_v` (`V`), `solar_current_a` (`A`), `temp_panel_c` (`°C`), `temp_battery_c` (`°C`), `bus_current_a` (`A`), `uptime_s` (`s`), `mode`, `eclipse_predicted` (`0`/`1`), `attitude_rate_dps` (`deg/s`), `rx_snr_db` (`dB`), `frames_received` (`count`), `frames_crc_fail` (`count`).
- **`command_log_stage1.csv` fields:** `timestamp`, `command` (e.g., `NO_OP`), `status` (e.g., `SUCCESS`).

### 3.2 `anomaly-scenario/ground_chain_rule.py`, `holdout_check.py`, `rehearse_response.rb`
- **Format:** Python / Ruby scripts and logs (`ground_chain_rule.log`, `holdout_check.log`, `ANOMALY_RESPONSE_REPORT.md`).
- **Provenance:** `generated` / `measured` test outputs from scenario & ground-chain triage checks (`detect_ground_chain_faults`, `one_run`, `verify_noop`).

---

## 4. Capture Pipeline Sidecars & Logs (`satops-pipeline/`)

### 4.1 Pass `sidecar.json` & `catalogue.jsonl`
- **Format:** JSON per pass (`passes/<pass_id>/sidecar.json`) and JSON Lines (`catalogue.jsonl`).
- **Provenance:** `measured` / `generated` at runtime by `satops-pipeline` (`supervisor.py`, `capture.py`, `decode.py`, `check.py`, `store.py`), except `min_cadu_frames = 100` (`min_cadu_frames_is_placeholder: true`), which is a `placeholder` threshold.
- **Key Fields:** `pass_id`, `satellite`, `norad_id`, `frequency_hz` (`Hz`), `pipeline_id`, `aos_utc`, `los_utc`, `max_elevation_deg` (`deg`), `planned_duration_s` (`s`), `code_version`, `triggered_at_utc`, `trigger_abort_reason`, `actual_start_utc`, `actual_stop_utc`, `sample_rate_hz` (`Hz`), `baseband_format` (`cs16`), `raw_iq_bytes` (`bytes`), `capture_abort_reason`, `decode_abort_reason`, `decode_complete`, `outcome`, `outcome_reasons`, `checks` (`cadu_bytes`, `cadu_frames_decoded`, `png_count`, `expected_iq_bytes`, `sample_completeness_ratio`), `raw_iq_kept`, `raw_iq_delete_after_utc`, `stored_at_utc`.
