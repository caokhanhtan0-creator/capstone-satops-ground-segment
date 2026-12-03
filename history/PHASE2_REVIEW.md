# Phase 2 Review - Core TT&C Checkpoint (`PHASE2_REVIEW.md`)

**Date:** November 12, 2026  
**Repository:** `satops-internship`  
**Author:** khanhtan  
**Scope:** Checkpoint review of Phase 2 (Sessions 10–20): TT&C architecture, COSMOS/OpenSatKit commanding, CubeSat beacon decoding, telemetry dashboard engineering, ground station access analysis, automated anomaly detection, simulated anomaly response, and technical documentation.

---

## 1. Concept Self-Check

| # | Question & Core Operational Concept | Answer Summary | Status |
| :-: | :--- | :--- | :---: |
| **1** | **Name the three TT&C functions and say why uplink and downlink use different frequencies.** | • **Telemetry (Downlink):** Spacecraft-to-ground continuous stream of housekeeping measurements (voltages, temperatures, attitude, mode).<br>• **Tracking (Position Determination):** Measurement of range, range-rate (Doppler shift), and angles to reconcile predicted orbit against reality.<br>• **Command (Uplink):** Ground-to-spacecraft control directives instructing mode shifts, burns, or resets.<br>• **Frequency Separation:** Uplink and downlink operate on separated frequencies (or different bands, e.g., VHF vs. UHF or S/X-band) to prevent local receiver desensitization (front-end swamping), avoid self-interference, and allow full-duplex simultaneous commanding and telemetry monitoring. | **Confident** |
| **2** | **Take one telemetry frame you decoded. Name its parts in order (sync, header, payload, check field) and say what the check field can and cannot tell you.** | • **Decoded Frame:** CELESTA AX.25 beacon (`beacon-decode/hexdump_baseline.txt`).<br>• **Order of parts:**<br>  1. *Frame Sync / Preamble:* Frame synchronization and HDLC flag (`0x7E`) stripping are performed by the demodulator prior to hexdump export (`hexdump_baseline.txt` begins directly with the AX.25 address octets `8c 68 96...`).<br>  2. *Header:* Destination/Source callsigns (`ROBUSTA-1U FX6FRB`), SSID, control (`0x03`), and PID (`0xF0`) bytes.<br>  3. *Payload / Data Field:* Housekeeping telemetry bytes (e.g., reset counter at `0x20`, battery voltage at `0x2B`, uptime at `0x30`).<br>  4. *Check Field:* Frame Check Sequence (FCS / CRC-16).<br>• **What it CAN tell you:** Mathematically proves whether the bits arrived unmutated across the RF channel (bit-error detection).<br>• **What it CANNOT tell you:** It cannot tell you whether the sensor that produced the data is healthy, whether the telemetry value is physically accurate, or whether the software parser decoded the bytes using the correct scale factor/offset. | **Confident** |
| **3** | **A command is sent and the spacecraft does not visibly react. Which two or three different things could explain that, and which telemetry would you look at to tell them apart?** | • **Explanation A: Uplink path or packet validation failure (Rejected command).** The command was corrupted by RF noise, had an invalid opcode, bad length, or checksum failure.<br>  *Telemetry to check:* `CMD_ERROR_COUNT` incrementing on the target app, plus error event messages in `CFE_EVS`.<br>• **Explanation B: Command was accepted but execution is delayed (Time-tagged/Stored command).** The command was valid and queued in flight software for future execution.<br>  *Telemetry to check:* `CMD_VALID_COUNT` increments by 1, but the physical state parameter remains unchanged until the execution timestamp expires.<br>• **Explanation C: Command routed to the wrong app or vehicle in wrong mode.** Command packet APID/target was misaddressed, or internal mode interlocks inhibited execution.<br>  *Telemetry to check:* Bridge app counters (`KIT_CI`), command rejection event messages in `CFE_EVS`, and vehicle `mode` flag. | **Confident** |
| **4** | **Why is a command counter that increased not, by itself, proof that the command did what you wanted?** | An increment in `CMD_VALID_COUNT` only proves that the flight computer's command ingest service received the packet, verified the checksum, recognized the opcode, and accepted it into the software bus. It does **not** prove that the downstream subsystem executed the physical action successfully (e.g., a heater switch could be stuck open, or an actuator could fail to spin). True command verification requires **closing the verification loop**: confirming the counter increment, reading the accepting event message in `CFE_EVS`, and observing the target physical telemetry parameter (e.g., temperature rise, attitude rate change) transition to the intended value. | **Confident** |
| **5** | **Your own Hanoi pass data showed weak signal at low elevation. Explain why in terms of distance (free-space path loss), and say roughly how many dB the difference was.** | As elevation drops toward the horizon, the slant range ($d$) between the ground station and the Low Earth Orbit satellite increases due to Earth curvature, attenuating signal power with distance squared ($\text{FSPL} \propto d^2$).<br>• In our Hanoi pass analysis (`GROUND_STATION_NOTES.md` §5 Part A, NOAA-19 at ~850 km LEO, 137.10 MHz), Pass 4 reached a maximum elevation of $36.73^\circ$ at TCA (slant range $1,280\text{ km}$, $\text{FSPL} = 137.35\text{ dB}$), whereas at the $5^\circ$ elevation mask the slant range stretched to $2,785\text{ km}$ ($\text{FSPL} = 144.09\text{ dB}$), giving a difference of **$\mathbf{6.74\text{ dB}}$** (a 4.7-fold power reduction).<br>• Comparing an overhead zenith pass ($90^\circ$ elevation, $800\text{ km}$ slant range, $\text{FSPL} = 133.24\text{ dB}$) against the $5^\circ$ horizon ($2,785\text{ km}$, $\text{FSPL} = 144.08\text{ dB}$) in `GROUND_STATION_NOTES.md` §6 Q1 yields a **$\mathbf{10.84\text{ dB}}$** difference. | **Confident** |
| **6** | **What is the difference between AOS, LOS and TCA, and what does an elevation mask change about the contact time you can plan on?** | • **AOS (Acquisition of Signal):** Timestamp when the spacecraft rises above the ground station's elevation mask.<br>• **LOS (Loss of Signal):** Timestamp when the spacecraft descends below the mask.<br>• **TCA (Time of Closest Approach):** Timestamp of maximum elevation, shortest slant range, and highest Doppler rate.<br>• **Effect of Elevation Mask:** Geometric horizon is $0^\circ$, but terrain, buildings, and atmospheric noise prevent reliable reception. Raising the elevation mask (e.g., from $0^\circ$ to $5^\circ$ or $10^\circ$) trims low-elevation minutes from the start and end of a pass. A higher mask decreases total usable contact time but guarantees that scheduled contact windows have sufficient link margin and line-of-sight clearance. | **Confident** |
| **7** | **Why does a digital CubeSat beacon need a different capture and decode approach from NOAA APT?** | • **Modulation & Bandwidth:** NOAA APT is an analog, continuous frequency-modulated subcarrier (137 MHz, 34 kHz bandwidth) broadcasting an image line-by-line in real time. A CubeSat beacon transmits short digital packet bursts (AFSK/BPSK/GMSK, 1200–9600 baud, typically UHF 435–438 MHz) once every 10–60 seconds, with total silence between bursts.<br>• **Doppler Shift:** At UHF (436 MHz), the Doppler swing ($\pm 10\text{ kHz}$) is triple that of VHF ($\pm 3\text{ kHz}$), exceeding the demodulator bandwidth.<br>• **Architecture:** APT can be decoded live on-the-fly directly to an image. CubeSat beacons require recording raw I/Q baseband to disk so that multiple offline demodulation sweeps with stepped frequency offsets ($\pm 5\text{ kHz}, \pm 10\text{ kHz}$) can be executed in `gr-satellites` to recover packets Doppler-shifted away from center. | **Confident** |
| **8** | **Why do real-time and stored telemetry need to be told apart on a dashboard?** | Real-time telemetry reflects the spacecraft's instantaneous state while within Line-of-Sight of an active ground station. Stored (dump) telemetry represents historical sensor frames recorded to onboard non-volatile memory during out-of-view orbital stretches and downlinked at high speed during a subsequent pass. If a dashboard does not distinguish them, an operator might mistake a historical sensor excursion recorded hours ago during eclipse for an ongoing active emergency, or evaluate stale data against real-time operational commanding limits. | **Needed a re-check** *(Re-checked Session 10 telemetry framing notes and Session 16 onboard memory buffer/playback rules to verify how high-speed playback dumps interact with dashboard freshness checks and prevent false active alarms).* |

---

## 2. Dashboard Clean-Clone Test (`telemetry-dashboard/`)

### 2.1 Clean-Clone Execution Log & Discrepancies
* **Test Environment:** Clean directory `/tmp/satops-clean-test/` cloned directly from GitHub repository `satops-internship`.
* **Raw Terminal Output from Clean Clone:**
  ```text
  Cloning into '/tmp/satops-clean-test'...
  done.
  Reading log file: /tmp/satops-clean-test/telemetry-dashboard/../beacon-decode/hexdump_baseline.txt
  Successfully parsed 1 frame(s) into /tmp/satops-clean-test/telemetry-dashboard/telemetry.csv
  Test datasets regenerated successfully in: /tmp/satops-clean-test/telemetry-dashboard/test_data
  ======================================= test session starts ========================================
  platform linux -- Python 3.11.13, pytest-9.1.1, pluggy-1.6.0 -- /usr/bin/python3.11
  cachedir: .pytest_cache
  rootdir: /tmp/satops-clean-test/telemetry-dashboard
  plugins: anyio-4.15.1
  collected 14 items

  test_status.py::test_nominal_values PASSED                                                   [  7%]
  test_status.py::test_exact_boundary_values PASSED                                            [ 14%]
  test_status.py::test_marginal_values PASSED                                                  [ 21%]
  test_status.py::test_out_of_range_values PASSED                                              [ 28%]
  test_status.py::test_no_data_and_invalid_inputs PASSED                                       [ 35%]
  test_status.py::test_freshness_fresh_stale_unknown PASSED                                    [ 42%]
  test_status.py::test_banner_never_green_when_freshness_unknown PASSED                        [ 50%]
  test_status.py::test_banner_worst_status_wins PASSED                                         [ 57%]
  test_status.py::test_app_unknown_timestamp_is_not_green PASSED                               [ 64%]
  test_status.py::test_app_fault_files_show_expected_banner PASSED                             [ 71%]
  test_status.py::test_app_integer_fields_display_their_values PASSED                          [ 78%]
  test_status.py::test_app_freshness_built_at_test_time[30-FRESH] PASSED                       [ 85%]
  test_status.py::test_app_freshness_built_at_test_time[1800-STALE] PASSED                     [ 92%]
  test_status.py::test_parsed_values_assertion PASSED                                          [100%]
  ================================== 14 passed, 1 warning in 1.59s ===================================
* **README Discrepancies / Fixes Applied:**
  - *Working Directory Independence:* `app.py`, `parse_log.py`, and `test_status.py` construct file paths using `os.path.dirname(os.path.abspath(__file__))`, running identically from both repo root (`streamlit run telemetry-dashboard/app.py`) and inside the folder (`cd telemetry-dashboard && streamlit run app.py`).
  - *Empty/Missing Files Handling:* `generate_test_data.py` must be executed to populate `test_data/` before running tests that inspect fault files. The README was updated to explicitly list `python3.11 telemetry-dashboard/generate_test_data.py` before testing.

### 2.2 Traceability of Three Telemetry Metrics
Every physical value rendered on the dashboard traces back to raw hex bytes in `beacon-decode/hexdump_baseline.txt`:

1. **Battery Voltage (`vbat_v` = $4.04\text{ V}$):**
   - *Raw Hex Byte:* `0xCA` located at frame offset `0x002B` (line 3, 12th byte).
   - *Decimal Equivalent:* $202_{10}$.
   - *Scaling Factor:* $\text{byte} \times 20\text{ mV}$ **(assumed, no ICD cited)**.
   - *Computation:* $202 \times 20\text{ mV} = 4,040\text{ mV} = \mathbf{4.04\text{ V}}$.
   - *Status:* Tagged as `OK` against placeholder limits ($3.70\text{ V} - 4.20\text{ V}$); frame layout unverified.
2. **Reset Counter (`reset_count` = $6$):**
   - *Raw Hex Bytes:* `06 00` located at frame offset `0x0020 - 0x0021` (line 3, 1st & 2nd bytes).
   - *Endianness & Conversion:* 16-bit unsigned integer, Little-Endian: `0x0006` = $\mathbf{6}$ **(assumed, no ICD cited)**.
   - *Status:* Tagged as `OK` against placeholder band ($0 - 50$); frame layout unverified.
3. **System Uptime (`uptime_s` = $1,062,664\text{ s}$):**
   - *Raw Hex Bytes:* `08 37 10 00` located at frame offset `0x0030 - 0x0033` (line 4, 1st to 4th bytes).
   - *Endianness & Conversion:* 32-bit unsigned integer, Little-Endian: `0x00103708` = $8 + (55 \times 256) + (16 \times 65,536) = \mathbf{1,062,664\text{ s}}$ ($\approx 12.3\text{ days}$, assumed, no ICD cited).
   - *Status:* Tagged as `OK` against placeholder band ($0 - 31,536,000\text{ s}$); frame layout unverified.

### 2.3 Fault-Injection Stress Test Results
The dashboard was tested against four distinct anomalous input files in `test_data/`:
* **Empty File (`empty.csv`):** Displays red critical warning: `⚠️ CRITICAL: File is empty or invalid! (NO DATA AVAILABLE)` via `st.error()` and stops execution cleanly without an unhandled traceback.
* **Single Row (`single_row.csv`):** Successfully renders the single frame without requiring historical buffers. Because timestamp is `"unknown"`, it displays the non-green banner: `⚠️ OVERALL SYSTEM STATUS: NOMINAL - FRESHNESS UNKNOWN`.
* **Out-of-Range Value (`fault_out_of_range.csv`):** Injected battery voltage $V_{bat} = 2.50\text{ V}$. Instantly triggers red overall banner: `🚨 OVERALL SYSTEM STATUS: OUT OF RANGE - IMMEDIATE ACTION REQUIRED!`. Summary table sorts `vbat_v` to the top in red.
* **Stale / Unknown Timestamps:**
  - `telemetry.csv` (timestamp `"unknown"`): Renders freshness as `Timestamp unknown - freshness cannot be assessed` and displays yellow warning banner (`NOMINAL - FRESHNESS UNKNOWN`).
  - `fresh_timestamp.csv` (fixed historical timestamp `2026-10-07`): Correctly evaluates elapsed time as $> 86,400\text{ s}$, rendering state as `STALE 🟠` and `Historical Pass`.
  - *True FRESH test:* Verified via `test_status.py::test_app_freshness_built_at_test_time` using dynamic timestamps generated at test time (stamped 30 s ago -> `FRESH 🟢`; stamped 30 min ago -> `STALE 🟠`).

### 2.4 Audit of Operating Thresholds (`limits.json`)
* **`vbat_v` ($3.70 - 4.20\text{ V}$ nominal, $3.20 - 4.35\text{ V}$ outer):** **Placeholder.** Derived from generic single-cell Li-ion chemical bounds; unverified against official CELESTA electrical power system ICD.
* **`obc_temp_c` ($-10.0 - +45.0^\circ\text{C}$ nominal, $-25.0 - +60.0^\circ\text{C}$ outer):** **Placeholder.** Represents standard industrial CubeSat component ranges; no thermal model datasheet cited.
* **`uptime_s` ($0 - 31,536,000\text{ s}$ nominal):** **Placeholder.** Arbitrary one-year operational window for an unsigned 32-bit counter.
* **`reset_count` ($0 - 50$ nominal, $0 - 200$ outer):** **Placeholder.** Assumed acceptable reboot threshold; only one frame observed in our dataset.
* *Honesty Declaration:* **0 of the 4 limits** are supported by official manufacturer ICD documentation. All 4 remain explicitly labeled as `"source": "placeholder"`.

---

## 3. Anomaly Handling Retrospective (Sessions 17–20)

### 3.1 Timeline Separation & Report Provenance
* **True Onset Time (`2026-10-09 02:04:00` UTC):** The physical instant the simulated attitude disturbance occurred. In `stage1.csv` row 126 (0-indexed minute 124), `attitude_rate_dps` stepped from $0.0088\text{ dps}$ to $0.1121\text{ dps}$ ($\Delta \dot{\theta} \approx +0.10\text{ dps}$), initiating solar peak degradation. Confirmed by `key.json` (`onset_minute: 124`). *Purpose in Report:* Establishes physical causality and calculates detector latency in Section 2 and Section 4.
* **First Flag Time (`2026-10-09 00:00:00` UTC vs. `02:05:00` UTC, incident clock):** At `00:00:00`, a mismatched pre-relearn baseline triggered false-alarm `large_residual` floods on healthy `batt_v` and `bus_current_a` from $t=0$ - this was not an operator-visible detection of the real fault. Under the relearned baseline (`baseline_stage1_124.json`), the true first flag of the attitude anomaly fired at `2026-10-09 02:05:00` UTC (`attitude_step_rule`, 1 min post-onset). *Purpose in Report:* Documents what the real-time detector presented to the operator in Section 2 and Section 3.
* **Decision Time (Incident clock vs. Development commits):** 
  - *Initial Stage 1 Decision*: Made on the incident clock **after the `05:59:00` telemetry sample (`06:00:00` data block)**, deciding `WAIT` and recording a preliminary power/thermal hypothesis (committed to Git in `197e387` on `2026-10-23 11:23:07 +0700`, followed by initial Stage 2 plan in `944a9fc`).
  - *Revised Diagnosis Decision*: Made with hindsight **after the end of Stage 3 telemetry (`11:59:00` / `12:00:00` data block)** following manual multi-column plotting (`plot_stage1.py`), revising root cause to attitude pointing anomaly (committed to Git in `2fedf7f` on `2026-10-27 16:06:35 +0700`).

### 3.2 Detector Coverage & Measured Gaps (`holdout_check.py`)
Evaluating detector performance across 60 fresh random scenarios (`anomaly-scenario/holdout_check.log`):
* **Detected Fault Families:**
  - `battery_degradation`: **13/13 detected** (median latency: 60 minutes).
  - `solar_attitude_fault`: **9/9 detected** (median latency: 1 minute).
  - `stuck_on_load`: **16/16 detected** (latency: 0 minutes).
  - `sensor_bias`: **8/8 detected** (latency: 0 minutes).
  - Pre-onset False Alarms: **0 across all 60 runs**.
* **Missed Fault Families (The Gap):**
  - `ground_chain_fault`: **0 of 14 detected (100% missed)** because `health_check.py` lacks rules for `rx_snr_db` and `frames_crc_fail`.
* **Proposed Ground-Chain Rule & Feasibility Check (`anomaly-scenario/ground_chain_rule.py`,`ground_chain_rule.log`):**
  - *Rule Definition & Latency Metric*: Trigger an alarm when `rx_snr_db < 6.0 dB` AND `frames_crc_fail > 0` across **10 consecutive 1-minute samples**. Latency is computed as (`first_flag_timestamp - onset_timestamp`) in minutes, where `first_flag_timestamp` is the 10th consecutive sample completing the rolling window (minimum possible latency is 9 minutes).
  - *Measured Output* (`anomaly-scenario/ground_chain_rule.log`, *60 unseeded runs using `secrets` module*):
    - Committed `anomaly-scenario/stages/stage1.csv` (benign 3-minute burst at `01:20–01:22`): **0 flags raised.**
    - Fresh 60-run hold-out sample: `ground_chain_fault` **9/9 detected, median detection latency 15 minutes** (latencies: `[9, 9, 11, 14, 15, 16, 17, 18, 23]` min), **pre-onset false alarms: 0** across all 60 runs.
  - *Tuning Disclosure:* Because these thresholds (`rx_snr_db < 6.0 dB` and a 10-minute consecutive window) were chosen with prior knowledge of `make_scenario.py`'s constants (~15 dB nominal SNR, ~3 dB fault SNR, and a 3-minute benign burst), this result is a feasibility check on the generator, not proof that the rule generalizes to unseen flight telemetry.

### 3.3 Hold-out Baseline Bias & Real-World Reality
* **Why the hold-out check is optimistic:** `holdout_check.py` reads `onset_minute` directly from `key.json` and sets `--clean-rows = onset_minute`. This guarantees the baseline is trained on a 100% clean pre-fault dataset without contamination.
* **What an operator must do without the key:** In real flight operations, the onset is unknown. The operator must plot multi-channel historical telemetry, verify that initial orbits exhibit stable periodic repetition, inspect variance and rate-of-change, and choose a conservative window prior to any step or divergence. Automated guardrails like `ATT_STEP_LIMIT = 0.05 dps` in `relearn_baseline.py` must be used to automatically reject windows containing anomalous data.

### 3.4 Raw Line Evidence from Repository Artifacts
1. **Statement 1:** *"Step-change in attitude_rate_dps from 0.0088 dps to 0.1121 dps occurred at 2026-10-09 02:04:00."*  
   - *Supporting File & Raw Line:* `anomaly-scenario/stages/stage1.csv`, line 126 (0-indexed minute 124; verified via `grep -n "02:04:00`"):  
     ```csv
     2026-10-09 02:04:00,11.50884374620428,2.257636118714555,49.20370779223184,19.555350761990304,1.2084248732336513,7440,NOMINAL,0,0.11209029096995066,16.50168117849456,60,0
     ```
2. **Statement 2:** *"Single NO_OP command executed with status SUCCESS at 01:40:00."*  
   - *Supporting File & Raw Line:* `anomaly-scenario/stages/command_log_stage1.csv`, line 2 (row 1):  
     ```csv
     2026-10-09 01:40:00,NO_OP,SUCCESS
     ```

### 3.5 Operational Contingency Protocol
If an unpredicted anomaly appears tomorrow:
* **First Five Actions in Order:**
  1. *Establish what is known:* Record raw telemetry values, affected channels, timestamps, and data freshness; strictly separate observation from interpretation.
  2. *Rule out the ground chain:* Inspect receiver SNR, frame drop rates, CRC checksum counters, and compare against independent SatNOGS network observations.
  3. *Formulate competing explanations:* State at least three hypotheses (including one benign operational cause like eclipse, and one ground-side issue).
  4. *Identify separating evidence:* Plot all analog telemetry channels (`plot_stage1.py`) across attitude, power, and thermal to isolate physical cross-correlations.
  5. *Read before write / Link check:* Perform a read-only telemetry poll via COSMOS; transmit a harmless `CFE_ES NOOP` to verify command path integrity before taking action.
* **One Action Explicitly Prohibited:**
  **DO NOT execute irreversible state-changing commands** (such as electrical bus load-shedding, blind component power-cycling, or OBC resets) on unverified hypotheses or stale data.

### 3.6 Critical Lessons & Habits
* **Vulnerability:** Under operational stress, operators tend to anchor to the first alarm cluster (e.g., misdiagnosing a healthy electrical bus due to detector baseline mismatch) and claim tests "passed" or files "missing" without running terminal verification commands (`git ls-files`, `grep -n`) and auditing raw execution logs.
* **Preventative Concrete Habit:** Always run `git ls-files` and `grep -n` before asserting file presence or line numbers, perform multi-channel analog plotting across all telemetry channels on a shared time axis, and require that every test claim cites a raw console output file containing verified timestamps and counter deltas.

---

## 4. Repo Audit Against Phase 2 Deliverables

| Session | Expected Deliverable Description | Status | Repository File Path / Artifact Location |
| :---: | :--- | :---: | :--- |
| **Session 10** | TT&C notes file with architecture & self-check answers | **Present** | `TT&C_Notes.md` |
| **Session 11** | COSMOS session log with real command execution & telemetry | **Present** | `COSMOS_Session_Log.md` |
| **Session 12** | COSMOS automation script committed | **Present** | scripts/cosmos_es_healthcheck.rb` (committed `a2854b8` on `2026-09-23`; executed in COSMOS Script Runner with all 3 tests passing, raw log in `scripts/cosmos_es_healthcheck.log`). |
| **Session 13** | Beacon decoding artifacts & report; raw IQ excluded | **Present** | `beacon-decode/` (`BEACON_DECODE.md`, `hexdump_baseline.txt`, `run_baseline.log`, `celesta_baseline.kiss`; raw IQ excluded). |
| **Sessions 14–15**| Telemetry dashboard, limits, tests, and fault data | **Present** | `telemetry-dashboard/` (`app.py`, `parse_log.py`, `status.py`, `limits.json`, `test_status.py`, `test_data/`, `telemetry.csv`, `README.md`). |
| **Session 16** | Ground station operations notes & access calculations | **Present** | `ground-station-notes/GROUND_STATION_NOTES.md` |
| **Session 17** | Health monitoring normal vs. anomalous notes & plots | **Present** | `health-monitoring/` (`NORMAL_VS_ANOMALOUS.md`, `normal.csv`, `anomalous.csv`, `plot_data.py`, `plot_normal.png`, `plot_anomalous.png`, `make_data.py`). |
| **Session 18** | Health check script, baseline, thresholds, tests, notes | **Present** | `health-monitoring/` (`health_check.py`, `baseline.py`, `baseline.json`, `thresholds.json`, `test_health_check.py`, `evaluate.py`, `DETECTION_NOTES.md`). |
| **Sessions 19–20**| Anomaly scenario, decision log, response report, audit | **Present** | `anomaly-scenario/` (`decision_log.md`, `ANOMALY_RESPONSE_REPORT.md`, `evidence_index.md`, `REPORT_NOTES.md`, `cosmos_check_log.md`, `rehearse_response.rb`, `run_stage1_check.py`, `baseline_stage1_124.json`, `health_check_stage1.log`, `report_audit.txt`, `report_audit_round2.txt`, `cold_reader_transcript.txt`, `holdout_check.py`, `holdout_check.log`). |

### Repository Hygiene Verification
* **No Secrets or Hidden Keys:** `anomaly-scenario/key.json` and `answer_key_blind.csv` are strictly excluded from git and stored externally (`~/satops-scenario-key/` and `~/answer_key_blind.csv`). Note: `health-monitoring/answer_key.csv` is committed for Session 18 evaluation.
* **No Compiled Cache Files:** `__pycache__` directories are untracked and excluded via `.gitignore`.
* **Branch Status (`git branch -a` / `git branch -a --merged main`)**
  - The repository has 14 remote branches (`origin/main`, `origin/ss21`, `origin/anomaly-report-fix`, `origin/dashboard-refinement`, `origin/fix-ss18`, `origin/fix-ss19-r4`, `origin/reviews15-17`, `origin/anomaly-report`, and 6 `origin/instructor-solution-*` branches).
  - Branches already merged into `main`: `anomaly-report`, `anomaly-report-fix`, `dashboard-refinement`, `fix-round-2`, `fix-ss18`, `fix-ss18-r5`, `fix-ss19-r4`, `ss_19`.
  - Unmerged active branch: `ss21` (contains `PHASE2_REVIEW.md`, awaiting review and diff verification before merging into `main`).

---

## 5. Open Issues & Technical Limitations

1. **Unreachable `else` Error Branch in `scripts/cosmos_es_healthcheck.rb`:** Executed in COSMOS Script Runner with all 3 tests passing (including `CCSDS_FUNCCODE 2` command rejection incrementing `CMD_ERROR_COUNT` to 1; raw log in `scripts/cosmos_es_healthcheck.log`). However, each test uses `if wait_check(...) else puts \"[FAIL]...\"`; in COSMOS Script Runner, `wait_check` raises an unhandled `CheckError` and pauses execution on timeout rather than returning `false`, making the `else` branches unreachable on failure.
2. **Unverified CELESTA Telemetry Specifications:** All limits in `telemetry-dashboard/limits.json` remain marked as `"source": "placeholder"` because official manufacturer ICD documentation for the ROBUSTA-1U platform was unavailable.
3. **Suspect OBC Temperature Reading:** The OBC temperature byte (`0x003A` = `0x00`) in `hexdump_baseline.txt` reads $0.0^\circ\text{C}$ and sits among adjacent zeroes, remaining unverified and suspect as an unpopulated zero-padding byte offset.
4. **Link-Layer Detector Blind Spot:** `health-monitoring/health_check.py` lacks production rules for `rx_snr_db` and `frames_crc_fail` (resulting in 0/14 detections in `holdout_check.log`). A 10-minute rolling rule (`rx_snr_db < 6.0` and `frames_crc_fail > 0`) is committed as a standalone feasibility check in `anomaly-scenario/ground_chain_rule.py` (with raw output in `ground_chain_rule.log`: 0 Stage 1 decoy false alarms, 9/9 detections, 15 min median latency), and remains to be integrated into `health_check.py`.
5. **Undefined Realignment Command Structure:** Step 3 of the anomaly response plan (attitude realignment via Stored Command) lacks a concrete command packet mnemonic and payload parameter specification in the flight database and cannot be executed on orbit until the ICD is defined.
6. **Duplicate Scripts in `scripts/`:** Duplicate GMAT scenario/TLE files (`NOAA19_Contacts_Hanoi.script`, `NOAA19_TLE.txt`) remain in `scripts/` (`test.txt` has been removed from the repository root).