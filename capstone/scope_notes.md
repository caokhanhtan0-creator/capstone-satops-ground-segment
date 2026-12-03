# Capstone Scope Notes (Session 31 - Draft Thinking, Parts A-F)

## Part A - Inventory of Existing Repository Components & Readiness

- `satops-pipeline/` (automated reception, planning, capture, decode, store, and review pipeline): runs cleanly; `satops-pipeline/tests` is verified in the test suite (baseline run in `capstone/telemetry/BASELINE_TESTS.txt` recorded 93 passed tests across component test suites). Partially validated for live hardware/pass conditions outside test fixtures.
- `telemetry-dashboard/` (telemetry status parsing, limit checking, freshness banner, and Streamlit dashboard): runs cleanly; `telemetry-dashboard/test_status.py` passes. Thresholds/limits in `telemetry-dashboard/limits.json` are exercise/placeholder limits rather than flight-qualified limits.
- `health-monitoring/` (baseline modeling, anomaly detection, and evaluation scripts): runs cleanly; `health-monitoring/test_health_check.py` passes. Tuned/evaluated on simulated data and small test sets; requires care against false alarms or over-fitting to synthetic patterns.
- `anomaly-assistant/` (evidence packet builder, validator rules including rule 2, prompt/client, and evaluation harness): runs cleanly; `anomaly-assistant/tests` passes. Evaluated on small dev/golden sets; two validator tokenization false rejects were analyzed in the Session 30 review artifacts (`anomaly-assistant/EVALUATION.md` and `starlink-case-study/STARLINK_CASE_STUDY.md`); see those files rather than restating here.
- `fleet-scheduling/` & `ground-network-twin/` (pass window prediction/scheduling and 24h ground network digital twin across policies/scenarios): run cleanly; `fleet-scheduling/test_scheduler.py` and `ground-network-twin/tests/test_twin.py` pass. Based on modeled windows/scenarios; requires clear separation of simulated vs. real data.
- `starlink-case-study/` (TLE analysis, visibility/handover scripts, and claims study): runs cleanly; `starlink-case-study/test_starlink_analysis.py` passes. Uses a frozen CelesTrak snapshot and secondary encyclopedia quotes where noted.

## Part B - Mission Statement and Measurable Objectives

- **Mission statement:** The mission operates a single low-Earth-orbit Earth-observation / weather-imaging CubeSat that captures periodic imaging payloads alongside housekeeping telemetry and downlinks data to free-tool ground stations. It reuses the existing reception pipeline, dashboard, anomaly detection/assistant tools, and pass-scheduling twin to demonstrate end-to-end ground operations. The system is built for solo engineering verification, capstone review, and portfolio documentation on a local Linux workstation.
- **OBJ-1 (End-to-end pass reception & scheduling):** Schedule and process 24-hour simulated ground station passes for the 500 km circular SSO mission so at least 85% of scheduled passes complete ingestion/check without unrecovered lock or state corruption, verified by running the pipeline/twin test and simulation workflow.
- **OBJ-2 (Health telemetry & data budget tracking):** Monitor spacecraft housekeeping channels and daily data volume (downlink capacity vs. generated payload and housekeeping data), flagging daily downlink shortfalls/backlog explicitly, verified by running telemetry/budget checks against generated daily logs.
- **OBJ-3 (Anomaly detection & grounded assistant response):** Detect injected telemetry anomalies within 15 minutes of onset with at most 1 false alarm per simulated day across seeded test runs, and produce validator-checked assistant reports without invented numbers, verified by pytest on anomaly detection and assistant tests.
- **OBJ-4 (Reproducible scope & milestone execution):** Maintain traceable numbers tied to committed scripts/outputs and complete Sessions 32-36 deliverables within free-tool constraints, verified by re-running `capstone/scope_numbers/compute_orbit_contacts.py` and checking committed session artifacts.

## Part C - Orbit and Contact Numbers (500 km Circular SSO)

- **Chosen orbit:** Circular low Earth orbit (`eccentricity = 0.0`) at `500.0 km` altitude and Sun-synchronous inclination `97.4018 deg` (computed via J2 nodal regression rate to match Sun-synchronous precession; ~06:00/18:00 or ~10:30 local node as a mission design choice—placeholder until mission node is fixed). Chosen to provide predictable LEO pass geometry and sun-synchronous lighting geometry for Earth/weather imaging while matching the 500 km sanity checks.
- **Computed values from `capstone/scope_numbers/compute_orbit_contacts.py` (saved in `capstone/scope_numbers/raw_output.txt`):**
  - Analytical circular period: `94.4691 min` (`15.2431` revolutions/day); sanity reference at 500 km is `94.62 min` and `15.22` revolutions/day above a `10.0 deg` mask (theoretical max pass `7.3773 min`, sanity reference `~7.4 min`).
  - 24h Skyfield propagation (`2026-11-27T00:00:00Z` to `2026-11-28T00:00:00Z`, `10 s` step, using a synthetic stand-in TLE `CAPSTONE-500KM-SSO-STANDIN`, NOT a real satellite TLE):
    - `Hanoi` (`21.0285 N, 105.8542 E`, mask `10.0 deg`): `2` passes, `13.50 min` total contact, shortest `6.33 min`, longest `7.17 min`.
    - `Svalbard` (`78.2232 N, 15.6267 E`, mask `10.0 deg`): `10` passes, `67.17 min` total contact, shortest `4.83 min`, longest `7.33 min`.
    - `Nairobi` (`-1.2921 S, 36.8219 E`, mask `10.0 deg`): `2` passes, `13.00 min` total contact, shortest `6.17 min`, longest `6.83 min`.
    - Combined across all 3 stations in 24h: `14` passes, `93.67 min` total contact, shortest pass `4.83 min`, longest pass `7.33 min`.
- **TLE staleness note:** Based on Session 4 and Session 16 pass-prediction behavior, SGP4/TLE pass timing drifts as drag and unmodeled perturbations accumulate; beyond ~1-2 days for a low ~500 km orbit, pass start/end times and peak elevation can shift enough to miss tight capture/scheduler windows without a fresh TLE update.

## Part D - Telemetry Table and Data Budget

- **Housekeeping telemetry channels (all ranges/cadences marked `placeholder` unless tied to an existing repo config/datasheet):**
  - `batt_v` | `V` | every `60 s` (placeholder) | nominal `11.40-12.60 V` (placeholder) | source: placeholder design value (no mission datasheet).
  - `batt_i` / `bus_current_a` | `A` | every `60 s` (placeholder) | nominal `0.20-2.50 A` (placeholder) | source: placeholder design value.
  - `panel_temp_c` | `degC` | every `60 s` (placeholder) | nominal `-20.0 to +60.0 degC` (placeholder) | source: placeholder design value.
  - `bus_temp_c` | `degC` | every `60 s` (placeholder) | nominal `0.0 to +40.0 degC` (placeholder) | source: placeholder design value.
  - `attitude_rate_dps` | `deg/s` | every `60 s` (placeholder) | nominal `0.0 to 1.0 deg/s` (placeholder) | source: placeholder design value.
  - `mode` | `enum/string` | every `60 s` or on change (placeholder) | nominal `NOMINAL / STANDBY / SAFE` (placeholder) | source: placeholder design value.
  - `reset_count` | `count` | every `60 s` (placeholder) | nominal `0` delta per pass (placeholder) | source: placeholder design value.
  - `uptime_s` | `s` | every `60 s` (placeholder) | nominal monotonically increasing (placeholder) | source: placeholder design value.
- **24-hour data budget (placeholder downlink rate and payload volume, computed from `93.67 min` total 3-station contact in `capstone/scope_numbers/raw_output.txt`):**
  - Assume placeholder downlink rate `38.4 kbps` (`38,400 bit/s`) with `0.80` protocol/link efficiency factor (accounting for framing/overhead):
    - Raw bits over `93.67 min` (`5,620.2 s`): `38,400 * 5,620.2 = 215,815,680 bits` (~`26.98 MB` in decimal `10^6` bytes or `25.73 MiB` in `2^20` bytes; using decimal `MB = 10^6 bytes` as in Session 31 example: `215,815,680 / 8 / 1,000,000 = 26.977 MB`).
    - Net downlink capacity after `0.80` efficiency (20% overhead): `26.977 * 0.80 = 21.58 MB/day` (placeholder).
  - Assume placeholder daily data generated: housekeeping (`8` channels at `60 s` = `1,440` samples/day, ~`0.50 MB/day` placeholder) + weather/Earth imaging payload (`6` images/day × `8.0 MB/image` = `48.00 MB/day` placeholder) -> total generated `48.50 MB/day` (placeholder).
  - **Budget deficit & resulting requirement:** Generated data (`48.50 MB/day` placeholder) exceeds net downlink capacity (`21.58 MB/day` placeholder) by `26.92 MB/day` (placeholder). This establishes a concrete operational requirement: either cap/compress payload volume per day, prioritize/queue payload products in storage, or accept a multi-day downlink backlog rather than dropping housekeeping telemetry.

## Part E - Operational Requirements and Ground Stations

- **Requirements (12 `shall` requirements across the 4 groups, mapped to objectives and Sessions 32-34):**
  - `REQ-C1` (Contact & scheduling | backs `OBJ-1` | Session 33): The scheduler shall generate a conflict-free pass schedule for the configured ground stations above the `10.0 deg` elevation mask from the active TLE input. Verification: run the pass planner/twin check on the 24-hour station pass set and verify zero overlapping bookings per station.
  - `REQ-C2` (Contact & scheduling | backs `OBJ-1` | Session 33): The system shall mark pass predictions as stale when TLE age exceeds the configured staleness limit (`placeholder: 48 hours`). Verification: run stale-TLE test case in pipeline/scheduler tests and confirm stale state is reported.
  - `REQ-C3` (Contact & scheduling | backs `OBJ-1` | Session 33): The ground twin/runner shall record station unavailability or mid-pass faults without crashing and report served vs. failed pass counts. Verification: run `ground-network-twin/tests/test_twin.py` and inspect output metrics.
  - `REQ-T1` (Telemetry & health monitoring | backs `OBJ-2` | Session 32): The telemetry parser shall ingest simulated housekeeping frames and classify channel values against configured nominal/limit ranges (`placeholder` limits). Verification: run `telemetry-dashboard/test_status.py` and verify nominal, boundary, and out-of-range classifications.
  - `REQ-T2` (Telemetry & health monitoring | backs `OBJ-2` | Session 32): The dashboard status view shall report data freshness (`FRESH` vs. `STALE` / `UNKNOWN`) using explicit timestamps rather than showing green on unknown age. Verification: run freshness unit tests in `telemetry-dashboard/test_status.py`.
  - `REQ-T3` (Telemetry & health monitoring | backs `OBJ-2` | Session 34): The scope and operations documentation shall label all placeholder telemetry limits and simulated data explicitly. Verification: inspect `capstone/CAPSTONE_SCOPE.md` and session notes for `placeholder` and `simulated` labels.
  - `REQ-A1` (Anomaly detection & response | backs `OBJ-3` | Session 32): The anomaly detector shall flag injected step/drift/dropout anomalies within `15` minutes of onset across seeded test scenarios. Verification: run `health-monitoring/test_health_check.py` and `anomaly-scenario/test_health_stage1.py`.
  - `REQ-A2` (Anomaly detection & response | backs `OBJ-3` | Session 32): The anomaly detector shall produce at most `1` false alarm per simulated 24-hour nominal run on the test fixture. Verification: run nominal health-check tests and count flagged windows.
  - `REQ-A3` (Anomaly detection & response | backs `OBJ-3` | Session 32): The anomaly assistant validator shall reject replies containing numbers absent from the evidence packet under `rule 2` (`no_invented_numbers`). Verification: run `anomaly-assistant/tests/test_validate.py` and `test_evaluate_assistant.py`.
  - `REQ-O1` (Operations & data handling | backs `OBJ-2` | Session 33): The data-budget check shall compute daily net downlink capacity vs. generated payload/housekeeping volume and log any backlog (`placeholder` parameters). Verification: run the data-budget calculation script/check on `capstone/scope_numbers/raw_output.txt` parameters.
  - `REQ-O2` (Operations & data handling | backs `OBJ-1`, `OBJ-4` | Session 33): The end-to-end capstone run shall keep housekeeping ingestion prioritized over bulk payload when daily downlink capacity is exceeded. Verification: execute the integrated Session 33 dry-run/test harness and inspect logged priorities/backlog.
  - `REQ-O3` (Operations & data handling | backs `OBJ-4` | Session 34): Every quantitative claim in `capstone/CAPSTONE_SCOPE.md` shall cite a source file, script, or command in the repository. Verification: run audit check / grep inspection across `capstone/CAPSTONE_SCOPE.md`.
- **Ground stations (`10.0 deg` elevation mask, free/public coordinates only, no paid ground networks):**
  - `Hanoi` (`21.0285 N, 105.8542 E`, `20.0 m`, mask `10.0 deg`) — local/hypothetical reference station.
  - `Svalbard` (`78.2232 N, 15.6267 E`, `400.0 m`, mask `10.0 deg`) — SatNOGS / high-latitude polar reference site.
  - `Nairobi` (`-1.2921 S, 36.8219 E`, `1795.0 m`, mask `10.0 deg`) — hypothetical equatorial/low-latitude reference station.

## Part F - Constraints, Out of Scope, Risks, and Milestones (Sessions 32-36)

- **Constraints:** Free and open-source tools only; zero paid cloud/API/ground-station services; runs on the user's local Linux machine (`khanhtan`) within remaining session time. All telemetry/pass/anomaly test data used for capstone verification is simulated unless explicitly identified as a real capture/TLE stand-in; simulated data is always labelled simulated, and unverified limits/rates are always labelled `placeholder`.
- **Out of scope (at least 5 items):**
  1. Flight software development or flashing real spacecraft hardware.
  2. Real uplink commanding to any orbiting satellite.
  3. Detailed orbital thermal/power subsystem simulation beyond simple budgets/profiles.
  4. Multi-satellite constellation operations or active collision-avoidance control loops.
  5. Mobile applications or paid commercial ground-station networks.
- **Top 5 risks and responses:**
  1. **Component integration friction across modules in Session 33:** Mitigate by keeping narrow file/JSON/CSV interfaces and running existing pytest suites early.
  2. **Overly easy or synthetic test scenarios masking edge cases:** Mitigate by testing boundary values, stale timestamps, missing channels, and seeded variations.
  3. **API quota or external network/service limits:** Mitigate by running offline/local fixtures and free tools only, with deterministic fallbacks.
  4. **Tooling or environment breakage (e.g., missing dependency or parser bug):** Mitigate by pinning Python 3.11 environment checks, keeping raw outputs, and logging validator false rejects separately.
  5. **Schedule slip across Sessions 32-36:** Mitigate by prioritizing core end-to-end telemetry + anomaly + pass integration first and cutting polish extras if behind.
- **Milestones for Sessions 32-36 (deliverable at end of session + first cut if behind):**
  - **Session 32 (Telemetry Analysis & Anomaly Detection Build):** Working mission telemetry ingestion/health/anomaly module with tests. First cut if behind: keep core threshold + basic anomaly check; defer extra multi-channel heuristics.
  - **Session 33 (Ground Station Comms & End-to-End Integration):** Integrated pipeline + scheduler/twin + dashboard/assistant flow with an end-to-end verification run. First cut if behind: run deterministic local/simulated pass replay; defer multi-scenario sweeps.
  - **Session 34 (Polish & Documentation):** Clean final docs, verified requirements traceability, and no `TODO` left unaddressed. First cut if behind: trim optional diagrams/extra narrative; keep required tables and verification commands.
  - **Session 35 (Online Presence):** Updated portfolio/GitHub summary presenting the scoped and verified capstone. First cut if behind: keep concise README/project card; defer extra blog/media polish.
  - **Session 36 (Final Review & Presentation):** Complete walkthrough, test verification output, and Q&A readiness. First cut if behind: shorten slide/demo commentary while keeping live/recorded end-to-end evidence intact.
