# Capstone Scope (`CAPSTONE_SCOPE.md`)

## 1 Mission and objectives

- **Mission statement:** The mission operates a single low-Earth-orbit Earth-observation / weather-imaging CubeSat that captures periodic imaging payloads alongside housekeeping telemetry and downlinks data to free-tool ground stations (simulated verification data; source: `capstone/scope_notes.md` Part B). It reuses the existing reception pipeline (`satops-pipeline/`), dashboard (`telemetry-dashboard/`), anomaly detection/assistant tools (`health-monitoring/`, `anomaly-scenario/`, `anomaly-assistant/`), and pass-scheduling/twin tools (`fleet-scheduling/`, `ground-network-twin/`) to demonstrate end-to-end ground operations (source: `capstone/scope_notes.md` Part A, Part B). The system is scoped for solo engineering verification, capstone review, and portfolio documentation on a local Linux workstation (source: `capstone/scope_notes.md` Part B).
- **OBJ-1 (End-to-end pass reception & scheduling):** Schedule and process 24-hour simulated ground station passes for the `500.0 km` circular SSO mission so at least `85%` of scheduled passes complete ingestion/check without unrecovered lock or state corruption, verified by running `env -u ANTHROPIC_API_KEY python3.11 -m pytest satops-pipeline/tests ground-network-twin/tests -v` and checking pass completion/outcome counts in the test run (source: `capstone/scope_notes.md` Part B, `capstone/scope_numbers/raw_output.txt`).
- **OBJ-2 (Health telemetry & data budget tracking):** Monitor spacecraft housekeeping channels and daily data volume (downlink capacity vs. generated payload and housekeeping data), flagging daily downlink shortfalls/backlog explicitly, verified by running `python3.11 capstone/scope_numbers/compute_data_budget.py` and `capstone/telemetry` evaluation checks (source: `capstone/scope_notes.md` Part B, Part D).
- **OBJ-3 (Anomaly detection & grounded assistant response):** Detect injected telemetry anomalies within `15` minutes of onset with at most `1` false alarm per simulated `4`-hour run across seeded test runs, and produce validator-checked assistant reports without invented numbers, verified by `env -u ANTHROPIC_API_KEY python3.11 -m pytest capstone/telemetry/test_telemetry_component.py anomaly-assistant/tests -v` and `capstone/telemetry/dev_results.csv` / `holdout_r1_results.csv` (source: `capstone/scope_notes.md` Part A, Part B).
- **OBJ-4 (Reproducible scope & milestone execution):** Maintain traceable numbers tied to committed scripts/outputs and complete Sessions 32–36 deliverables within free-tool constraints, verified by re-running `python3.11 capstone/scope_numbers/compute_orbit_contacts.py` and checking committed session artifacts (source: `capstone/scope_notes.md` Part B, Part F, `capstone/scope_numbers/compute_orbit_contacts.py`).

## 2 Orbit and contact numbers

- **Orbit parameters:** Circular low Earth orbit (`eccentricity = 0.0`, source: `capstone/scope_numbers/raw_output.txt`) at altitude `500.0 km` above equatorial radius `6378.137 km` (`capstone/scope_numbers/compute_orbit_contacts.py`) and Sun-synchronous inclination `97.4018 deg` (source: `capstone/scope_numbers/raw_output.txt`). Selected local node time: **`10:30` descending node** (chosen to provide consistent mid-morning daylight imaging lighting while defining the orbital phase / RAAN geometry; source: `capstone/scope_notes.md` Part C). Chosen for predictable LEO pass geometry and sun-synchronous lighting geometry for Earth/weather imaging while matching the `500 km` sanity checks (source: `capstone/scope_notes.md` Part C).
- **Command used:** `python3.11 capstone/scope_numbers/compute_orbit_contacts.py` (output saved in `capstone/scope_numbers/raw_output.txt`; uses a synthetic stand-in TLE `CAPSTONE-500KM-SSO-STANDIN`, not a real satellite TLE; simulated propagation over `2026-11-27T00:00:00Z to 2026-11-28T00:00:00Z (10 s step)`).
- **Analytical & sanity check (`500 km` circular orbit, `10.0 deg` elevation mask; source: `capstone/scope_numbers/raw_output.txt`):**
  - Period: `94.6163 min` (`raw_output.txt`) vs. sanity reference `94.62 min` (`raw_output.txt`).
  - Revolutions per day: `15.2194` (`raw_output.txt`) vs. sanity reference `15.22` (`raw_output.txt`).
  - Theoretical max pass above `10.0 deg` mask: `7.3833 min` (`raw_output.txt`) vs. sanity reference `~7.4 min` (`raw_output.txt`).
- **24-hour contact metrics across 3 orbital phases (`RAAN = 45, 135, 250 deg`, `10.0 deg` elevation mask, simulated propagation with stand-in TLE; single-phase values are phase-dependent, not universal across all RAANs; source: `capstone/scope_numbers/raw_output.txt`):**

| Orbital Phase Sample | Total Passes (3 Stations) | Total Contact (min) | Pass Duration Range (min) | Source |
|---|---:|---:|---|---|
| `RAAN=45 deg` | 14 (2 HN / 10 SV / 2 NB) | 94.50 (13.67 HN / 68.00 SV / 12.83 NB) | 5.00–7.50 | `capstone/scope_numbers/raw_output.txt` |
| `RAAN=135 deg` | 17 (3 HN / 11 SV / 3 NB) | 99.00 (16.17 HN / 68.83 SV / 14.00 NB) | 1.67–7.50 | `capstone/scope_numbers/raw_output.txt` |
| `RAAN=250 deg` | 16 (3 HN / 11 SV / 2 NB) | 97.50 (16.17 HN / 68.33 SV / 13.00 NB) | 1.83–7.50 | `capstone/scope_numbers/raw_output.txt` |

  - Across the three sampled phases, total 24-hour contact across Hanoi, Svalbard, and Nairobi ranges from `94.50` to `99.00 min` (`capstone/scope_numbers/raw_output.txt`).
- **TLE staleness limit:** Based on Session 4 and Session 16 pass-prediction behavior recorded in `capstone/scope_notes.md` Part C, SGP4/TLE pass timing drifts as drag and unmodeled perturbations accumulate; beyond `~1-2` days at `~500 km` altitude, pass start/end times and peak elevation can shift enough to miss tight capture/scheduler windows without a fresh TLE update.

## 3 Telemetry table and data budget

- **Housekeeping telemetry channels (all cadences and nominal ranges below are `placeholder` design values; no flight datasheet is provided; simulated telemetry):**

| Channel Name | Unit | Cadence (`placeholder`) | Nominal Range (`placeholder`) | Source |
|---|---|---|---|---|
| `batt_v` | `V` | every `60 s` (`placeholder`) | `11.40-12.60 V` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `bus_current_a` | `A` | every `60 s` (`placeholder`) | `0.20-2.50 A` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `panel_temp_c` | `degC` | every `60 s` (`placeholder`) | `-20.0 to +60.0 degC` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `bus_temp_c` | `degC` | every `60 s` (`placeholder`) | `0.0 to +40.0 degC` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `attitude_rate_dps` | `deg/s` | every `60 s` (`placeholder`) | `0.0 to 1.0 deg/s` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `mode` | `enum/string` | every `60 s` or on change (`placeholder`) | `NOMINAL / STANDBY / SAFE` (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `reset_count` | `count` | every `60 s` (`placeholder`) | `0` delta per pass (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |
| `uptime_s` | `s` | every `60 s` (`placeholder`) | monotonically increasing (`placeholder`) | `capstone/scope_notes.md` Part D (`placeholder`) |

- **24-hour data budget (`placeholder` downlink rate and payload generation rates applied to the 3-phase contact range `94.50–99.00 min` in `capstone/scope_numbers/raw_output.txt` and `capstone/scope_numbers/budget_output.txt`):**
  - Script output (`python3.11 capstone/scope_numbers/compute_data_budget.py` -> `capstone/scope_numbers/budget_output.txt`): `contact_min_range=94.5..99.0 net_mb=21.77..22.81 gen_mb=48.50 deficit_min=25.69`.
  - Downlink capacity (`placeholder: 38.4 kbps` = `38,400 bit/s`, `placeholder: 0.80` efficiency / `20%` overhead, decimal `MB = 10^6 bytes`): net daily downlink is `21.77–22.81 MB/day` (`placeholder`) across the three sampled RAAN phases (`capstone/scope_numbers/budget_output.txt`).
  - Daily data generated (`placeholder` rates from `capstone/scope_notes.md` Part D, simulated mission data): housekeeping (`~0.50 MB/day` `placeholder`) + imaging payload (`6` images/day × `8.0 MB/image` = `48.00 MB/day` `placeholder`) = `48.50 MB/day` (`placeholder`).
  - **Budget shortfall & operational consequence:** Generated data (`48.50 MB/day` `placeholder`) exceeds net daily downlink capacity (`21.77–22.81 MB/day` `placeholder`) by at least `25.69 MB/day` (`placeholder`). Consequently, the mission must cap/compress daily payload volume, prioritize housekeeping and selected payload products, or accept a multi-day storage/downlink backlog (`capstone/scope_notes.md` Part D, `capstone/scope_numbers/budget_output.txt`).

## 4 Operational requirements table

| ID | Requirement | Verification Method | Shown in Which Session |
|---|---|---|---|
| `REQ-C1` | The scheduler shall generate a conflict-free pass schedule for the configured ground stations above the `10.0 deg` elevation mask from the active TLE input (`OBJ-1`, `capstone/scope_numbers/raw_output.txt`). | **PASS** — Command: `env -u ANTHROPIC_API_KEY python3.11 -m pytest fleet-scheduling/test_scheduler.py capstone/integration/test_stage_components.py -v`; raw output: `capstone/integration/out/nominal_raan45_s11/schedule_simulated.json` (`14` conflict-free passes, `94.50 min`). | Session 33 |
| `REQ-C2` | The system shall mark pass predictions as stale when TLE age exceeds the configured staleness limit (`placeholder: 48 hours`, `OBJ-1`, `capstone/scope_notes.md` Part C/E). | **PASS** — Command: `env -u ANTHROPIC_API_KEY python3.11 -m pytest satops-pipeline/tests/test_step4_plan.py capstone/integration/test_run_capstone.py capstone/integration/test_integration_review_r1.py -k "stale_tle or e2 or test_5" -v`; raw output: `test_e2_stale_tle_49h_vs_47h` (`49.0 h` -> `tle_stale=true`, `P4a_margin_15s`; `47.0 h` -> `tle_stale=false`) and `test_5` (fail-closed on `NaN`/`-5`/`inf`; note: `tle_age_hours` is caller-supplied input and aged-TLE orbit drift is not simulated). | Session 33 |
| `REQ-C3` | The ground twin/runner shall record station unavailability or mid-pass faults without crashing and report served vs. failed pass counts (`OBJ-1`, `ground-network-twin/tests/test_twin.py`). | **PASS** — Command: `env -u ANTHROPIC_API_KEY python3.11 -m pytest ground-network-twin/tests/test_twin.py capstone/integration/test_run_capstone.py capstone/integration/test_integration_review_r1.py -k "station_failure or e3 or test_6" -v`; raw output: `test_e3_station_outage_svalbard` (`completed=12`, `failed=2`, `STATION_OFFLINE_AT_AOS`) and `test_6` (`STATION_OUTAGE_MID_PASS` at `90 s` credits `0.3456 MB`; all `simulated`). | Session 33 |
| `REQ-T1` | The telemetry parser shall ingest simulated housekeeping frames and classify channel values against configured nominal/limit ranges (`placeholder` limits, `OBJ-2`, `capstone/scope_notes.md` Part D/E). | Run `env -u ANTHROPIC_API_KEY python3.11 -m pytest telemetry-dashboard/test_status.py capstone/telemetry/test_telemetry_component.py -v` and verify classifications. | Session 32 |
| `REQ-T2` | The dashboard status view shall report data freshness (`FRESH` vs. `STALE` / `UNKNOWN`) using explicit timestamps rather than showing green on unknown age (`OBJ-2`, `telemetry-dashboard/test_status.py`). | Run `env -u ANTHROPIC_API_KEY python3.11 -m pytest telemetry-dashboard/test_status.py -k freshness -v`. | Session 32 |
| `REQ-T3` | The scope and operations documentation shall label all placeholder telemetry limits and simulated data explicitly (`OBJ-2`, `capstone/scope_notes.md` Part D/F). | Inspect `capstone/CAPSTONE_SCOPE.md` and `capstone/telemetry/TELEMETRY_COMPONENT.md` for `placeholder` and `simulated` labels. | Session 34 |
| `REQ-A1` | The anomaly detector shall flag injected anomalies within `15` minutes (`900 s`) of onset across seeded test scenarios (`OBJ-3`, `capstone/telemetry/TEST_PLAN.md`). | Run `python3.11 capstone/telemetry/make_data.py --dev && python3.11 capstone/telemetry/run_evaluation.py --split dev --out-csv capstone/telemetry/dev_results.csv --strict` (exit code 1 and a `REQ-A1 FAIL` line if any fault is missed or later than `900 s`); hold-out results: `capstone/telemetry/holdout_r1_results.csv` (`301`-`312`) and `capstone/telemetry/holdout_r2_results.csv` (`401`-`412`). | Session 32 |
| `REQ-A2` | The anomaly detector shall produce at most `1` false alarm per simulated `4`-hour (`240`-step) nominal run, and no flag at all in a benign decoy run, on the test fixture (`OBJ-3`, `capstone/telemetry/TEST_PLAN.md`). | Run the same `--strict` command and read the `REQ-A2 FAIL` lines (or `PASS`); `false_alarms` counts are in `capstone/telemetry/dev_results.csv` , `capstone/telemetry/holdout_r1_results.csv`, and `capstone/telemetry/holdout_r2_results.csv`. | Session 32 |
| `REQ-A3` | The anomaly assistant validator shall reject replies containing numbers absent from the evidence packet under `rule 2` (`no_invented_numbers`, `OBJ-3`, `capstone/scope_notes.md` Part A/E). | Run `env -u ANTHROPIC_API_KEY python3.11 -m pytest anomaly-assistant/tests/test_validate.py anomaly-assistant/tests/test_evaluate_assistant.py -v`. | Session 32 |
| `REQ-O1` | The data-budget check shall compute daily net downlink capacity vs. generated payload/housekeeping volume and log any backlog (`placeholder` parameters, `OBJ-2`, `capstone/scope_numbers/compute_data_budget.py`). | **PASS** — Command: `python3.11 capstone/scope_numbers/compute_data_budget.py > capstone/scope_numbers/budget_output.txt && env -u ANTHROPIC_API_KEY python3.11 -m pytest capstone/integration/test_stage_components.py -k downlink -v`; raw output: `capstone/scope_numbers/budget_output.txt` and `capstone/integration/out/nominal_raan45_s11/downlink_queue_simulated.json` (`21.7728 MB` capacity vs. `48.50 MB` generated). | Session 33 |
| `REQ-O2` | The end-to-end capstone run shall keep housekeeping ingestion prioritized over bulk payload when daily downlink capacity is exceeded (`OBJ-1`, `OBJ-4`, `capstone/scope_notes.md` Part D/E). | **PASS** — Command: `env -u ANTHROPIC_API_KEY python3.11 -m pytest capstone/integration/test_run_capstone.py capstone/integration/test_integration_review_r1.py -k "test_e4_half_link_rate_preserves_housekeeping_req_o2 or test_8 or test_9" -v`; raw output: `hk_delivered_mb=0.5000`, `hk_backlog_mb=0.0` at `19.2 kbps` (`E4`), FIFO oldest-payload eviction (`test_8`), and byte-exact payload resume (`test_9`; fixed `0.25 MB` chunk framing is design intent only; all values `simulated` / `placeholder`). | Session 33 |
| `REQ-O3` | Every quantitative claim in `capstone/CAPSTONE_SCOPE.md` shall cite a source file, script, or command in the repository (`OBJ-4`, `capstone/scope_notes.md` Part B/E). | Run audit check / grep inspection across `capstone/CAPSTONE_SCOPE.md`. | Session 34 |

## 5 Ground stations

All ground stations below use free/public coordinates with a `10.0 deg` elevation mask and no paid ground-station services (source: `capstone/scope_notes.md` Part C, Part E; `capstone/scope_numbers/raw_output.txt`):

| Station Name | Coordinates & Altitude | Elevation Mask | Facility Classification | Source |
|---|---|---|---|---|
| Hanoi | `21.0285 N, 105.8542 E`, `20.0 m` | `10.0 deg` | hypothetical/local reference station | `capstone/scope_numbers/raw_output.txt` |
| Svalbard | `78.2232 N, 15.6267 E`, `400.0 m` | `10.0 deg` | SatNOGS / polar reference site | `capstone/scope_numbers/raw_output.txt` |
| Nairobi | `-1.2921 S, 36.8219 E`, `1795.0 m` | `10.0 deg` | hypothetical reference station | `capstone/scope_numbers/raw_output.txt` |

## 6 Constraints

- Free and open-source tools only; zero paid cloud, API, or ground-station services; runs on the local Linux workstation (`khanhtan`) within remaining session time (source: `capstone/scope_notes.md` Part F).
- Data provenance rule: all capstone telemetry, pass, and anomaly test data is simulated unless explicitly identified as a real capture or TLE stand-in; simulated data is always labelled simulated, and unverified limits/rates are always labelled `placeholder` (source: `capstone/scope_notes.md` Part C, Part D, Part F).

## 7 Out of scope

1. Flight software development or flashing real spacecraft hardware (`capstone/scope_notes.md` Part F).
2. Real uplink commanding to any orbiting satellite (`capstone/scope_notes.md` Part F).
3. Detailed orbital thermal/power subsystem simulation beyond simple budgets/profiles (`capstone/scope_notes.md` Part F).
4. Multi-satellite constellation operations or active collision-avoidance control loops (`capstone/scope_notes.md` Part F).
5. Mobile applications or paid commercial ground-station networks (`capstone/scope_notes.md` Part F).

## 8 Risks and responses

1. **Component integration friction across modules in Session 33:** Keep narrow file/JSON/CSV interfaces and run existing `pytest` suites early (source: `capstone/scope_notes.md` Part A, Part F).
2. **Overly easy or synthetic test scenarios masking edge cases:** Test boundary values, stale timestamps, missing channels, and seeded variations (source: `capstone/scope_notes.md` Part A, Part F).
3. **API quota or external network/service limits:** Run offline/local fixtures and free tools only, with deterministic fallbacks (source: `capstone/scope_notes.md` Part F).
4. **Tooling or environment breakage (e.g., missing dependency or parser bug):** Pin Python 3.11 environment checks, keep raw outputs, and log validator false rejects separately (source: `capstone/scope_notes.md` Part A, Part F).
5. **Schedule slip across Sessions 32–36:** Prioritize core end-to-end telemetry + anomaly + pass integration first and cut polish extras if behind (source: `capstone/scope_notes.md` Part F).

## 9 Milestones for Sessions 32 to 36

| Session | Focus | End-of-Session Deliverable | First Cut If Behind | Source |
|---|---|---|---|---|
| Session 32 | Telemetry Analysis & Anomaly Detection Build | Working mission telemetry ingestion/health/anomaly module with tests | Keep core threshold + basic anomaly check; defer extra multi-channel heuristics | `capstone/scope_notes.md` Part F |
| Session 33 | Ground Station Comms & End-to-End Integration | Integrated pipeline + scheduler/twin + dashboard/assistant flow with end-to-end verification run | Run deterministic local/simulated pass replay; defer multi-scenario sweeps | `capstone/scope_notes.md` Part F |
| Session 34 | Polish & Documentation | Clean final docs, verified requirements traceability, and no unaddressed `TODO` | Trim optional diagrams/extra narrative; keep required tables and verification commands | `capstone/scope_notes.md` Part F |
| Session 35 | Online Presence | Updated portfolio/GitHub summary presenting the scoped and verified capstone | Keep concise README/project card; defer extra blog/media polish | `capstone/scope_notes.md` Part F |
| Session 36 | Final Review & Presentation | Complete walkthrough, test verification output, and Q&A readiness | Shorten slide/demo commentary while keeping live/recorded end-to-end evidence intact | `capstone/scope_notes.md` Part F |

## 10 Open items

- Selected local node time is set to **`10:30` descending node** in Section 2; exact RAAN/local-time tuning for a specific Hanoi pass window is deferred and documented in `LIMITATIONS.md` (`capstone/CAPSTONE_SCOPE.md` Section 2).
- **Retained as explicit `placeholder` design parameters for `capstone-v1.0`:** Downlink rate (`38.4 kbps`), efficiency (`0.80`), payload size (`6` images/day × `8.0 MB`), TLE staleness limit (`48 hours`), and housekeeping nominal ranges remain explicitly labelled `placeholder` across all tables and outputs (`LIMITATIONS.md`).
- **Resolved in Session 33:** Addressed both `anomaly-assistant` validator tokenization false rejects from Session 30 in `anomaly-assistant/validate.py` (masking ISO-8601 timestamps before line-number extraction and narrowing `issue` command verb matching in `next_checks`), verified by `test_repro_false_reject_1_iso_year_after_word_line` and `test_repro_false_reject_2_readonly_file_review_with_noun_issue` in `anomaly-assistant/tests/test_validate.py`.

## 11 Self-check

1. **Verifying a requirement with a command and what failure looks like (`REQ-A3`):** Run `env -u ANTHROPIC_API_KEY python3.11 -m pytest anomaly-assistant/tests/test_validate.py anomaly-assistant/tests/test_evaluate_assistant.py -v` (source: `capstone/CAPSTONE_SCOPE.md` Section 4). The requirement fails if any `pytest` check fails or if the validator accepts a reply containing numbers absent from the evidence packet under `rule 2` (`no_invented_numbers`).
2. **Placeholder number and where it is addressed/flagged:** The downlink rate of `38.4 kbps` (yielding `21.77–22.81 MB/day` net downlink across the 3 sampled RAAN phases; source: `capstone/scope_notes.md` Part D and `capstone/scope_numbers/budget_output.txt`) is a `placeholder`. It is explicitly marked `placeholder` in Section 3 and listed in Section 10 (`Open items`) to be updated when hardware/mission link parameters are fixed or kept explicitly marked as `placeholder`.
3. **Objective most likely to be missed and first cut if behind:** `OBJ-1` (end-to-end 24-hour pass scheduling and ingestion/check workflow across stations) is most exposed to integration friction during Session 33. If behind schedule, the first cut is running multi-scenario sweeps and extra variations, preserving a single deterministic 24-hour pass replay and core verification test first (source: `capstone/CAPSTONE_SCOPE.md` Section 8 and Section 9).
4. **Why ground contacts, not the satellite, often limit daily downlink:** For a `500.0 km` circular LEO pass above a `10.0 deg` elevation mask, individual passes last only `1.67` to `7.50 min` (`94.50–99.00 min` total across Hanoi, Svalbard, and Nairobi in 24 hours across the 3 sampled phases; source: `capstone/scope_numbers/raw_output.txt`; `simulated`). Even if onboard storage or transmitter capability allows more, total daily contact time is bounded by orbital pass geometry and station visibility windows.
