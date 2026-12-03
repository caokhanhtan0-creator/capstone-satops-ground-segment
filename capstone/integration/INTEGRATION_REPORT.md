# End-to-End Capstone Integration Report (`INTEGRATION_REPORT.md`)

All telemetry datasets, pass timelines, and ground-network runs in this report are **`simulated`**, and mission link/buffer/payload rates (`38.4 kbps`, `0.80` efficiency, `0.50 MB/day` housekeeping, `6` images/day × `8.0 MB`, `128.0 MB` buffer, `48 h` TLE staleness threshold) are **`placeholder`** design values from `capstone/CAPSTONE_SCOPE.md`.

---

## 1. End-to-End Architecture & Narrow File Interfaces

Rather than rewriting existing session tools, the integration runner (`capstone/integration/run_capstone.py`) connects every repository component through documented CSV and JSON files (`capstone/integration/INTERFACES.md`) and two thin adapters (`capstone/integration/adapters/`):

```text
[Stage 1: Stand-in TLE & Age Check (REQ-C2)]
      │  standin_tle_config.json (provenance: stand-in_simulated)
      ▼
[Stage 2: predict_capstone_windows.py]
      │  windows_capstone_simulated.csv (satellite,station,start_utc,end_utc,max_el_deg)
      ▼
[Stage 3: adapters/scheduler_adapter.py ──► fleet-scheduling/scheduler.py (weighted_interval_dp)]
      │  schedule_simulated.json (P3_best_value or P4a_margin_15s when stale)
      ▼
[Stage 4: adapters/twin_adapter.py ──► ground-network-twin/twin.py]
      │  twin_passes_simulated.csv + twin_event_log_simulated.json
      ▼
[Stage 5: downlink_budget.py (Housekeeping First, REQ-O2)]
      │  downlink_queue_simulated.json (byte-exact resumable payload, 128.0 MB buffer)
      ▼
[Stage 6: capstone/telemetry/make_data.py]
      │  onboard_trace_simulated.csv -> pass_<pass_id>_telemetry_delivered_simulated.csv (rows recorded before LOS only; 11-column DATA_CONTRACT.md)
      ▼
[Stage 7: capstone/telemetry/detector.py + telemetry-dashboard/status.py + anomaly-assistant (no-key)]
      │  telemetry_analysis_simulated.json (spacecraft vs. ground_chain isolation)
      ▼
[Stage 8: run_capstone.py Manifest & Audit]
         manifest.json (written on both PASSED and FAILED runs)

```

---

## 2. Ground Station Communication Strategy Summary

Full decision rules and quantitative justifications are recorded in `capstone/integration/GROUND_STATION_STRATEGY.md` (committed at `94de7cf` before code):

* **Three-station roles (`10.0 deg` mask, `capstone/scope_numbers/raw_output.txt`):** **Svalbard (`78.2232 N, 15.6267 E`)** acts as the high-frequency polar payload backbone (`10–11` passes/day, `68.00–68.83 min/day`, `71.96%` of total contact at `RAAN=45°`); **Hanoi (`21.0285 N, 105.8542 E`)** serves as the local operations reference site (`2–3` passes/day, `13.67–16.17 min/day`); **Nairobi (`-1.2921 S, 36.8219 E`)** provides equatorial gap-filling (`2–3` passes/day, `12.83–14.00 min/day`).
* **Scheduling & TLE staleness (`REQ-C1`, `REQ-C2`):** Nominal passes (`tle_age_hours <= 48.0`) use **`P3_best_value`** (`weighted_interval_dp`, `0.0 s` margin). When `tle_age_hours > 48.0`, the system flags `tle_stale = true` and switches to **`P4a_margin_15s`** (`15.0 s` trim at AOS and LOS = `30.0 s` per pass) to absorb boundary timing drift without dropping contacts.
* **Fault isolation & receive-only constraint (`REQ-C3`):** Station outages fail active passes (`STATION_OUTAGE_MID_PASS` with partial byte credit) or upcoming passes (`STATION_OFFLINE_AT_AOS`, `0.0 MB`) while preserving `completed + failed == scheduled`. Frame-corruption bursts (`crc_ok = 0`) are isolated to `domain = "ground_chain"` rather than triggering spacecraft fault alarms, and all station operations remain strictly receive-only.

---

## 3. Downlink Arithmetic & Queue Design Summary

From `CAPSTONE_SCOPE.md` Section 3 (`38.4 kbps` = `38,400 bit/s`, `0.80` framing efficiency, decimal `1 MB = 10^6 bytes`):

* **Effective throughput:** $(38,400 \times 0.80) / 8 = 3,840\text{ bytes/s} = 0.00384\text{ MB/s} = 0.2304\text{ MB/min}$.
* **Single-pass vs. image size:** The longest pass in `raw_output.txt` (`7.50 min = 450 s`) delivers **$1.728\text{ MB}$** (`test_downlink_known_answer_single_pass_and_raan45_day`), so one **`8.0 MB` (`placeholder`)** image requires **`4.63` max-duration passes** and can never finish in a single contact.
* **Daily deficit & 7-day backlog:** Across `RAAN = 45°, 135°, 250°` (`94.50–99.00 min/day`), net downlink capacity is **`21.77–22.81 MB/day`** (`21.7728 MB` at `RAAN=45°`). After subtracting **`0.50 MB/day` (`placeholder`)** for priority housekeeping (`REQ-O2`), **`21.27–22.31 MB/day`** remains for payload (`~2.7` images/day vs. `6` images/day = `48.00 MB/day` generated), producing a daily shortfall of **`25.69–26.73 MB/day`** (`179.83–187.11 MB` over 7 days).
* **Queue rules (`capstone/integration/downlink_budget.py`):** (1) Housekeeping (`0.50 MB/day`) is always drained first; (2) images are segmented into **`0.25 MB` (`placeholder`)** resumable chunks across passes; (3) the **`128.0 MB` (`placeholder`)** onboard payload buffer evicts the oldest incomplete payload image first (`FIFO oldest-payload eviction`) when full while never dropping housekeeping; (4) operationally, tasking throttles capture from `6` to `2–3` images/day (`16.0–24.0 MB/day`) once buffer occupancy reaches `>= 80%` (`102.4 MB`).

---

## 4. End-to-End Integration Test Results (`E1`–`E7` vs. `EXPECTED.md`)

All expected figures were hand-computed and committed in `capstone/integration/EXPECTED.md` (`359d8a5`) **before** running `run_capstone.py`. Every scenario matched `EXPECTED.md` (`10 passed` across `test_stage_components.py` and `test_run_capstone.py`):

| Test ID | Scenario | Expected (`EXPECTED.md`) | Actual Result (`pytest` / Committed Output) | Status |
| --- | --- | --- | --- | --- |
| **`E1`** | Nominal Day (`RAAN=45°`, `tle_age=6.0 h`, `seed=11`) | `14` passes (`2 HN / 10 SV / 2 NB`), `94.50 min`, `21.7728 MB` cap, `hk=0.5000 MB`, `pay=21.2728 MB`, `backlog=26.7272 MB`, `flags=0`, `dashboard=success` | Exact match in `test_e1_nominal_day_raan45` and committed run `capstone/integration/out/nominal_raan45_s11/manifest.json` | **PASS** |
| **`E2`** | Stale TLE (`49.0 h` vs. `47.0 h`, `REQ-C2`) | `49.0 h` -> `tle_stale=true`, `P4a_margin_15s` (`15.0 s` margin), `87.50 min`, `20.1600 MB` cap, `hk=0.5000 MB`, `pay=19.6600 MB`; `47.0 h` -> `tle_stale=false`, `94.50 min` | Exact match in `test_e2_stale_tle_49h_vs_47h` | **PASS** |
| **`E3`** | Svalbard Outage (`11:00Z–13:30Z`, `REQ-C3`) | `completed=12`, `failed=2` (`STATION_OFFLINE_AT_AOS`), `14.83 min` lost, `79.67 min` usable, `18.3552 MB` cap, `hk=0.5000 MB`, `pay=17.8552 MB` | Exact match in `test_e3_station_outage_svalbard` | **PASS** |
| **`E4`** | Half Downlink Rate (`19.2 kbps`, `REQ-O2`) | `10.8864 MB` cap, `hk_delivered=0.5000 MB` (`100%`, `backlog=0.0`), `pay_delivered=10.3864 MB`, `pay_backlog=37.6136 MB`, `1` image | Exact match in `test_e4_half_link_rate_preserves_housekeeping_req_o2` | **PASS** |
| **`E5`** | Spacecraft Fault (`seed=106`, `battery_voltage_sag`) | `detector_ran=true`, `flag_count > 0`, `domain="spacecraft"`, `out_of_range:batt_v`, `dashboard_overall_level="error"` | Exact match in `test_e5_spacecraft_fault_during_pass` | **PASS** |
| **`E6`** | Ground-Chain Burst (`seed=104`, `corrupted_frame_burst`) | `detector_ran=true`, `flag_count > 0`, `domain="ground_chain"`, `ground_link_crc_drop`, zero `spacecraft` fault | Exact match in `test_e6_ground_chain_burst_during_pass` | **PASS** |
| **`E7`** | Broken Stage (`missing_windows_csv` at Stage 3) | Stops at `failed_stage="stage3_schedule"`, `outcome="FAILED"`, downstream `NOT_RUN`, never emits `'no alarm'`, writes `manifest.json` | Exact match in `test_e7_broken_stage_stops_and_writes_failed_manifest` | **PASS** |

---

## 5. Requirements Verification (`CAPSTONE_SCOPE.md` Section 4)

| Requirement | Status | Verification Command & Raw Output Reference |
| --- | --- | --- |
| **`REQ-C1`** | **PASS** | `env -u ANTHROPIC_API_KEY python3.11 -m pytest fleet-scheduling/test_scheduler.py capstone/integration/test_stage_components.py -v` -> `capstone/integration/out/nominal_raan45_s11/schedule_simulated.json` (`14` conflict-free passes, `94.50 min`). |
| **`REQ-C2`** | **PASS** | `env -u ANTHROPIC_API_KEY python3.11 -m pytest satops-pipeline/tests/test_step4_plan.py capstone/integration/test_run_capstone.py -k "stale_tle or e2" -v` -> `test_e2_stale_tle_49h_vs_47h` (`49.0 h` -> `tle_stale=true`, `P4a_margin_15s`; `47.0 h` -> `tle_stale=false`). |
| **`REQ-C3`** | **PASS** | `env -u ANTHROPIC_API_KEY python3.11 -m pytest ground-network-twin/tests/test_twin.py capstone/integration/test_run_capstone.py -k "station_failure or e3" -v` -> `test_e3_station_outage_svalbard` (`completed=12`, `failed=2`, `scheduled=14`). |
| **`REQ-O1`** | **PASS** | `python3.11 capstone/scope_numbers/compute_data_budget.py > capstone/scope_numbers/budget_output.txt && env -u ANTHROPIC_API_KEY python3.11 -m pytest capstone/integration/test_stage_components.py -k downlink -v` -> `capstone/integration/out/nominal_raan45_s11/downlink_queue_simulated.json` (`21.7728 MB` vs. `48.50 MB`). |
| **`REQ-O2`** | **PASS** | `env -u ANTHROPIC_API_KEY python3.11 -m pytest capstone/integration/test_run_capstone.py -k test_e4_half_link_rate_preserves_housekeeping_req_o2 -v` -> `hk_delivered_mb=0.5000`, `hk_backlog_mb=0.0` at halved `19.2 kbps` rate. |

---

## 6. Session 30 Validator False-Reject Fixes (`anomaly-assistant/validate.py`)

Both false rejects recorded in `anomaly-assistant/EVALUATION.md` Section 11.3 (`dev_w5_fix3/audit.jsonl` Rows 8 and 12) were reproduced first as failing tests in `anomaly-assistant/tests/test_validate.py`, fixed with one isolated change each in `anomaly-assistant/validate.py` (`85c4208`), and verified without relaxing any bad-reply rejection rule:

1. **ISO timestamp year read as line number (`Row 8`):** Masked `ISO_TS_RE` in `_extract_line_numbers()` so `"split line 2026-10-09T02:05:00Z"` does not extract `2026` as a CSV line number (`test_repro_false_reject_1_iso_year_after_word_line` now passes, while invented line references such as `line 9999` remain rejected).
2. **Read-only file review with noun `"issue"` flagged as command (`Row 12`):** Narrowed Rule 5 `next_checks` regex so `"issue"` only triggers when followed by a command/action object (`command`, `telecommand`, `cmd`, `uplink`, `reset`, `reboot`, `mode`, `set_`, `safe_hold`) rather than matching `"detector sensitivity issue"` (`test_repro_false_reject_2_readonly_file_review_with_noun_issue` now passes, while `Send NOOP` and `Restart the onboard computer` remain rejected).
3. **Suite verification:** `env -u ANTHROPIC_API_KEY python3.11 -m pytest anomaly-assistant/tests -v` -> **`41 passed, 1 warning in 10.61s`**.

---

## 7. Clean-Clone Verification Output

Verified from a fresh clone of branch `ss33` with `ANTHROPIC_API_KEY` unset across all `30` test files (`anomaly-assistant`, `anomaly-scenario`, `capstone/integration`, `capstone/telemetry`, `fleet-scheduling`, `ground-network-twin`, `health-monitoring`, `satops-pipeline`, `starlink-case-study`, `telemetry-dashboard`):

```text
env -u ANTHROPIC_API_KEY python3.11 -m pytest $TEST_FILES -v
...
194 passed (130 across non-pipeline folders + 64 in satops-pipeline)

```

---

## 8. Limitations & Engineering Notes

* **Simulated data & placeholder parameters:** Orbit contacts use the synthetic stand-in TLE `CAPSTONE-500KM-SSO-STANDIN` (`RAAN = 45.0 deg`), telemetry uses simulated 60 s cadence datasets (`capstone/telemetry/make_data.py`), and link/buffer parameters (`38.4 kbps`, `0.80`, `0.50 MB/day`, `6 × 8.0 MB`, `128.0 MB`) are unverified `placeholder` design numbers.
* **Single-pass telemetry replay per run (`Stage 6`):** In each 24-hour run, Stage 6–7 attaches a 240-step (`4`-hour) simulated telemetry trace to the first completed pass (`PASS-001`) to exercise detector + dashboard + no-key assistant integration; multi-pass continuous telemetry streaming across all 14 contacts is deferred.
* **No live LLM API calls:** Stage 7 uses `anomaly-assistant/client.py`'s deterministic `build_no_key_fallback()` checked by `validate_reply()`, keeping all verification offline and zero-cost.

---

## 9. Self-Check Answers

1. **Why connect components with narrow file interfaces instead of rewriting them into one monolith?**
* Narrow CSV/JSON interfaces preserve each module's existing contract and unit tests (`173` existing tests across 9 sessions continued passing unmodified), isolate failures to a single stage boundary (`manifest.json`), and allow any component to be swapped or upgraded independently.


2. **Why does housekeeping (`0.50 MB/day`) still finish 100% in `E4` when the downlink rate is cut in half (`19.2 kbps`)?**
* Even at `19.2 kbps` (`0.00192 MB/s`), `94.50 min` (`5670 s`) of contact yields `10.8864 MB` of net capacity. Because `downlink_budget.py` drains the `0.5000 MB` housekeeping queue strictly before allocating any bandwidth to imaging payload (`REQ-O2`), housekeeping takes the first `260.42 s` (`4.34 min`) and completes `100%`, pushing the entire `10.8864 MB` capacity reduction onto the lower-priority payload backlog (`37.6136 MB`).


3. **How does the integrated pipeline prevent a ground-station frame-corruption burst (`E6`) from being misreported as a spacecraft fault?**
* `capstone/telemetry/detector.py` inspects `crc_ok` and `rssi_dbm` independently from spacecraft bus channels (`batt_v`, `bus_current_a`, `attitude_rate_dps`), tagging `corrupted_frame_burst` (`seed=104`) with `ground_link_crc_drop` and `domain = "ground_chain"`. Stage 7 propagates `domain = "ground_chain"` into `telemetry_analysis_simulated.json` and the evidence packet (`kind = "ground"`), keeping spacecraft fault status clear.


4. **Why must `run_capstone.py` still write `manifest.json` when an intermediate stage fails (`E7`)?**
* A silent crash leaves operators guessing which stage failed or whether downstream artifacts came from an older run. Writing `manifest.json` with `outcome = "FAILED"`, `failed_stage = "stage3_schedule"`, explicit `failure_reason`, and `status = "NOT_RUN"` on all downstream stages guarantees fail-closed auditability and prevents stale or unexecuted detector stages from ever being misread as `'no alarm'`.


### Instructor Round-1 Review Questions (`Explain it`)

5. **Why must the detector see only rows recorded before LOS of the delivering pass, and what does `7590 s` tell you about `REQ-A1` when you describe the system to a reviewer?**
   - Under store-and-forward LEO operations, telemetry rows recorded after `PASS-001` LOS (`03:54:50Z`, i.e., `03:55Z–03:59Z`, 5 of the 240 onboard rows) are still stored onboard the spacecraft and have not reached the ground yet; passing them into Stage 7 would leak future onboard measurements before the next contact (`08:17:40Z` over Svalbard). Meanwhile, `7590 s` (`2 h 06 min 30 s` between `first_flag_utc = 01:41:00Z` and `ground_awareness_utc = 03:47:30Z` AOS) demonstrates to a reviewer that `REQ-A1` (`900 s` detection latency) measures only **algorithmic detector latency once telemetry arrives on the ground**, whereas **end-to-end operator awareness latency** is governed by the orbital contact gap (`7590 s` in `E5` and `8790 s` in `E6`).
6. **The newest row of `E6` is nominal. Why is a green overall banner still wrong, and why did the instructor leave `status.py` alone and escalate in the runner instead?**
   - In `E6`, the `corrupted_frame_burst` occurs from `01:20Z` to `01:32Z` and ends more than two hours before `PASS-001` LOS (`03:54:50Z`), so the newest delivered row (`03:54:00Z`) has `crc_ok = 1` and nominal channels (`dashboard_latest_row_level = "success"`). Displaying a green all-OK banner when 8 frames in the delivered pass dump were corrupted violates the Session 15 rule (*never show all-green when bad data occurred*) because an operator glancing at the top banner would miss a resolved or transient burst inside the pass. Leaving `telemetry-dashboard/status.py` untouched preserves its intentional Session 15 design contract (single-row status plus a separate freshness bar where STALE does not override the main banner, pinned by `telemetry-dashboard/test_status.py`), while escalating `dashboard_overall_level` to `"warning"` inside `run_capstone.py` enforces pass-wide and staleness safety for the integrated Capstone run.
7. **Changing `chunk_size_mb` from `0.25` to `3.0` changes no number. What would change if chunks were really modelled, and which `EXPECTED.md` values would then be wrong?**
   - `downlink_budget.py` currently transfers payload **byte-exactly** (`send_now = min(head["remaining_mb"], rem_cap)`), ignoring `chunk_size_mb`. If discrete whole-chunk framing were actually enforced (requiring an entire `chunk_size_mb` block to fit within a pass's remaining capacity), every pass would discard a fractional tail remainder $r_i \in [0, 	ext{chunk\_size\_mb})$ (losing up to $14 	imes 0.25 = 3.50	ext{ MB}$ across 14 passes for `0.25 MB` chunks, and reducing payload delivery to **`0.0 MB`** for `3.0 MB` chunks because even the longest `7.50 min` pass carries only `1.728 MB < 3.0 MB`). In `EXPECTED.md`, **`payload_delivered_mb`, `completed_images`, `partial_image_progress_mb`, and `payload_backlog_mb` across `E1`, `E2`, `E3`, and `E4`** would all change (lower delivered payload, fewer completed images, and larger payload backlog), whereas `total_capacity_mb` and `hk_delivered_mb` (`0.5000 MB`, drained before payload) would remain unchanged for `0.25 MB` chunks.

## Instructor round-1 corrections (Session 33 review)

These lines correct statements above that the code does not do. The code and tests are the authority (`test_integration_review_r1.py`).

1. **Mid-pass outage reason.** The twin names it `STATION_OUTAGE_MID_PASS` (not `STATION_OFFLINE_MID_PASS`). The at-AOS reason is `STATION_OFFLINE_AT_AOS`. Partial bytes are credited (`test_6`: outage 90 s into the Svalbard pass gives `0.3456 MB`, capacity `20.3904 MB`).
2. **Chunks are not modelled.** `downlink_budget.py` resumes byte-exactly; `chunk_size_mb` (`0.25 MB`, `placeholder`) is only recorded in the output and does not change any number (`test_9`). A real 0.25 MB chunk would waste the unused tail of each pass and lower the delivered MB below the `EXPECTED.md` values. Treat "32 chunks per image" as a design intent, not a tested behaviour.
3. **Eviction is tested on one day only.** The 128 MB buffer rule is exercised with 24 images/day (`test_8`: oldest 8 images, 64 MB, dropped; generated = delivered + dropped + backlog). The "Day 5" figure is arithmetic (`5 x 26.73 = 133.65 MB`), not a multi-day run. The 80 % throttle policy is a plan; no code applies it.
4. **Retransmission is not implemented.** A ground-chain burst is classified `ground_chain` and never changes what Stage 5 delivers.
5. **Telemetry reaches the ground only through a pass.** Stage 6 now records a 240-row trace onboard and delivers only the rows with timestamp <= LOS of the first completed pass that ends at least 10 rows after the trace start (`pass_<id>_telemetry_delivered_simulated.csv`). The detector sees only those rows. `first_flag_utc` is data time; `ground_awareness_utc` is `max(first flag, AOS of the delivering pass)`. For E5 that is `01:41:00Z` -> `03:47:30Z`, `7590 s`; for E6 `01:21:00Z` -> `03:47:30Z`, `8790 s`. REQ-A1 (900 s) is a detector requirement; the operator-visible delay is set by the contact gap.
6. **Ground-chain faults are injected without regard to contact.** In E6 the burst is at 01:20Z, when no station sees the satellite. A real CRC burst can only happen during a pass. This is a limitation of the generator, not a result.
7. **TLE age is an input, not a measurement.** `tle_age_hours` is supplied by the caller; windows are not recomputed from an aged TLE, so 49 h and 1000 h give the same `P4a_margin_15s` schedule. NaN, negative or infinite ages now fail Stage 1 (`FAILED`, downstream `NOT_RUN`) instead of reading as fresh.
8. **Dashboard banner.** `dashboard_latest_row_level` is the newest row only; `dashboard_overall_level` is escalated to `warning` when the detector flagged anything in the delivered rows or the data is `STALE` at viewing time (`--viewed-after-s`). Before this fix E6 showed `success` with 8 flags.
