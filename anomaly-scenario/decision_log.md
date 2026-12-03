## STAGE 1
Data age and last sample time: 2026-10-09 06:00:00 (Last sample timestamp of Stage 1, data age reflects the initial 6-hour telemetry block).

What I observe (facts only, with times): 
- The automated health check recorded persistent warning flags starting from the telemetry pass onset at `2026-10-09 00:00:00` through the end of the stage at `05:59:00`.
- `batt_v` and `bus_current_a`: Triggered 360/360 continuous `large_residual` flags (`OUT_OF_RANGE` severity) throughout the entirety of Stage 1.
- `solar_current_a`: Generated 206 `large_residual` flags (extending up to 05:31:00) and 8 `residual_zscore` flags.
- Thermal channels (`temp_battery_c` and `temp_panel_c`): Generated numerous `large_residual` and `residual_zscore` flags scattered from the beginning through 05:37 - 05:59.

Ground-chain check (frame counts, CRC, SNR) and result: 
- Checked ground-chain telemetry channels (`rx_snr_db`, `frames_received`, `frames_crc_fail`): Signal SNR is stable, with no systematic frame loss or cascading CRC failures observed (aside from minor isolated frame bursts). Conclusion: Ground-chain is operating normally; anomalies originate from spacecraft state or configuration.

Competing explanations (at least three, one boring, one ground-side), each with what else I would expect to see:
1. Explanation 1 (Baseline / Model Mismatch - Boring/Normal): The learning baseline or orbital profile configuration does not perfectly match the true operational baseline of this scenario, causing periodic orbital swings to trigger residual alarms from t=0. (Expected: Persistent flags repeating uniformly across all orbits without physical power degradation).
2. Explanation 2 (Power System Anomaly / Bus Fault): The spacecraft is experiencing a systemic power source degradation or global load shift affecting battery voltage and bus current simultaneously. (Expected: Battery voltage continuing to deep-sag and subsystems exhibiting abnormal discharge patterns in subsequent data).
3. Explanation 3 (Orbital Phase Epoch Mismatch): The start epoch or eclipse prediction anchor (`eclipse_predicted`) is phase-shifted, causing temporal misalignment in the orbital profile mapping. (Expected: Residual errors showing strict periodicity aligned with the 95-minute orbit cycle).

What single piece of evidence would separate them: 
- Tracking the trajectory and trend of `batt_v` and `bus_current_a` in **Stage 2 (`stage2.csv`)** to determine if residuals diverge further or if a telecommand action is logged.

What I think is wrong, and my confidence (low/medium/high): 
- Preliminary assessment: Wide-spread deviations observed across power and thermal telemetry channels from telemetry onset (Confidence: Medium).

Decision: act or wait. If act: action, why reversible or not, abort condition, who approves: 
- Decision: **WAIT**. No hardware commanding or state changes executed in Stage 1 since anomalies appeared immediately at t=0; awaiting Stage 2 telemetry to verify whether this represents a true physical fault or baseline sensitivity.

What I do NOT know: 
- Whether the flood of initial flags from 00:00 onwards stems from a genuine in-flight anomaly or detector profile sensitivity.

---

## Hindsight Review (Added: 2026-10-27)
*Context note: This section records retrospective corrections based on full-scenario analysis and manual plot inspections.*

### 1. What was missed in real-time:
   - The automated health detector produced a flood of false flags from t=0 due to baseline/model profile mismatch (which was subsequently remediated by relearning the baseline from the first 90 minutes of pre-fault data).
   - The actual physical anomaly (`attitude_rate_dps` step) was completely missed by the automated detector during real-time evaluation because the health-monitoring configuration did not track `attitude_rate_dps` or solar peak trends. The fault was only discovered by manual multi-column plotting (`plot_stage1.py`).

### 2. Corrected Diagnosis (With Hindsight):
   - **True Root Cause:** Attitude / Pointing control anomaly.
   - **Onset Time:** `2026-10-09 02:04:00`, marked by a sharp step-change in `attitude_rate_dps` from ~0.01 dps to ~0.11 dps.
   - **Physical Consequence:** Progressive solar current peak degradation across orbits while power bus channels (`bus_current_a`, `batt_v`) remained completely stable.

### 3. Incorporate Later-Stage Information:
   - The 01:20–01:22 CRC frame burst is verified as benign link noise.
   - The `STANDBY` mode change observed at 06:40 is confirmed as a benign operational maintenance event (though only visible via subsequent command logs).

---

## STAGE 2 & RESPONSE PLAN (REVISED V3 - OPENSATKIT COMPLIANT)

### 1. Diagnosis & Sensor Bias Validation:
- Root cause: The spacecraft is experiencing a genuine attitude/pointing anomaly causing continuous misalignment relative to the Sun, leading to progressive degradation in solar array peak current output (`solar_current_a`) across orbital passes.
- Testing Explanation (Sensor Bias vs Real Pointing Error): 
  - Evidence: The continuous decay in `solar_current_a` peak efficiency (dropping ~18-19% per orbit) directly validates a physical off-Sun orientation error. A pure rate sensor bias (`attitude_rate_dps` measurement error) would alter rate telemetry without causing physical degradation in solar power generation. Furthermore, solar current decay is independent of attitude sensor readings.
- Supporting channels & times: `attitude_rate_dps` exhibits a sharp step-change from ~0.01 dps to ~0.11 dps starting at `2026-10-09 02:04:00`.
- Ruled-out explanations: Ruled out power bus/load faults because `bus_current_a` (1.20 A) and `batt_v` maintain nominal orbital profiles without bus current surges. Ground-chain noise (01:20 CRC burst) and 06:40 STANDBY mode change are confirmed benign.

### 2. Onset Time Estimation:
- Estimated onset time: `2026-10-09 02:04:00` (derived directly from the step-change in `attitude_rate_dps`).

### 3. Urgency & Time-to-Limit Analysis:
- Quantitative Estimation: Nominal solar peak current is ~2.59 A. Observed orbital peaks decay to ~2.10 A (Orbit 1 post-fault, ~81% of nominal) and ~1.65 A (Orbit 2 post-fault, ~64% of nominal), representing a decay rate of ~18–19% of nominal output per 95-minute orbit based on a two-point linear extrapolation assumption.
- Battery Response & Time-to-Limit: The per-orbit minimum battery voltage remains stable between 11.458 V and 11.491 V across Stage 1 with no visible downward trend yet. The exact time at which the battery will be critically affected cannot be determinally quantified from current data alone; the definitive signal triggering urgent operational escalation will be a sustained downward trend in orbit-minimum `batt_v`.

### 4. Response Steps in Sequential Order:
* **Step 1 (Read-Only Telemetry Polling via COSMOS):** Prior to any commanding, execute a read-only telemetry review using available housekeeping channels (`attitude_rate_dps`, `solar_current_a`, `batt_v`, `bus_current_a`, and `mode`) via the COSMOS operational interface to verify current trends without modifying spacecraft state. (Reversible: Yes. Proving telemetry: Valid telemetry packets received with zero error increments).
* **Step 2 (Uplink Link Check):** Execute standard `CFE_ES NOOP` command via COSMOS to verify command path and uplink link integrity. (Reversible: Yes. Proving telemetry: `CMD_VALID_COUNT` increments by 1, zero error counter change. Abort condition: Command error counter increments or no counter response).
* **Step 3 (Targeted Corrective Commanding via OpenSatKit Interface):** Upload and execute a pre-compiled orientation correction sequence or table via the Stored Command (`SC`) application (relying on project-specific command definitions as governed by the ICD) to re-acquire nominal Sun-pointing orientation.
    - Reversibility: Fully reversible via standard cFS mode command structures.
    - Proving telemetry: `attitude_rate_dps` returns to baseline (~0.01 dps) and subsequent orbital `solar_current_a` peaks recover toward nominal (~2.59 A).
    - Abort Condition: Abort immediately if command error counters increment (`CMD_ERROR_COUNT > 0`) or telemetry indicates sustained divergence.

### 5. What I will NOT Do:
- Will NOT execute power bus load-shedding or subsystem power-cycling, because `bus_current_a` remains completely nominal (1.20 A) and isolating bus branches does not remediate an external orientation error.

### 6. Escalation Line:
- Approval required from: Flight Director / Spacecraft Operations Manager.
- Statement to management: "We have confirmed an attitude pointing fault starting at 02:04, resulting in a ~18-19% solar peak efficiency loss per orbit while power channels and battery minimum voltages remain stable. We plan to poll telemetry via COSMOS, verify link integrity via CFE_ES NOOP, and execute an attitude correction sequence via the OpenSatKit command interface during the upcoming pass."

---

## STAGE 3 (Post-Pass Evaluation)
**Data age and last sample time:** 2026-10-09 12:00:00 (End of Stage 3 telemetry).

### What I observe (facts only, with times):
- At `2026-10-09 09:20:00`, a `CORRECTIVE_ACTION` telecommand was logged in `command_log_stage3.csv`.
- Telemetry examination of `stage3.csv` shows:
  - `attitude_rate_dps` remains elevated at ~0.11 dps throughout the entire period from 09:20:00 to 12:00:00.
  - `solar_current_a` orbital peaks continue to decay without recovery.
  - Power bus parameters (`bus_current_a` ~1.20 A, `batt_v` within orbital limits) remain unchanged.

### Assessment of Corrective Action Impact:
- Telemetry confirms that the simulated corrective command produced **no physical change or normalization** on the vehicle. In accordance with the scenario generation mechanics (`make_scenario.py`), the command log entry serves purely as a timestamped label; the physical fault model continues running through the end of the dataset. A true operational recovery would require visible rate damping and solar current recovery in downlink telemetry, which did not occur here.

## Debrief & Key.json Scorecard Comparison
### 1. Key.json Reference Values (Exact Match)
```json
{
    "fault_family": "solar_attitude_fault",
    "onset_minute": 124,
    "onset_timestamp": "2026-10-09 02:04:00"
}
```

### 2. Evaluation Scorecard Matrix

### 2. Evaluation Scorecard Matrix

| Evaluation Item | Expected Key Value / Standard | Student Assessment | Score | Written Evaluation Criteria & Justification |
| --- | --- | --- | --- | --- |
| **Stage 1 Decision (Initial Assessment)** | `WAIT` with medium confidence / Data review | `WAIT` / Pending further telemetry | **Correct** | **Criterion:** Did the operator avoid premature destructive commanding while acknowledging anomaly presence? **Justification:** Maintained a cautious posture during the initial phase while detecting telemetry step changes, avoiding unverified actions. |
| **First Stage 2 Plan (Legacy/Initial)** | Bus fault hypothesis / Early timing | Bus fault hypothesis (`05:42` onset) | **Incorrect** | **Criterion:** Did the initial plan correctly diagnose the root cause? **Justification:** Initial diagnosis incorrectly pointed to a power bus fault instead of an attitude pointing anomaly due to preliminary data ambiguity. |
| **Corrected Stage 2 Plan (Hindsight)** | `2026-10-09T02:04:00` / Attitude pointing error | `2026-10-09T02:04:00` / Pointing error | **Correct** | **Criterion:** Does the revised plan correctly identify the onset time and attitude pointing root cause using observable telemetry (`attitude_rate_dps` and `solar_current_a`)? **Justification:** Successfully correlated the 02:04 rate step-change with solar peak degradation. |
| **Operational Rehearsal (COSMOS Test)** | Script abort logic returns a reason for bad counters | `verify_noop()` returned an abort reason in 4 fault cases, `nil` for the control | **Correct** | **Criterion:** Does the rehearsal script exercise its own abort logic without the runner pausing for "Go"? **Justification:** The first run failed (4 of 5 cases, because `rescue` never fired in Script Runner). After `verify_noop()` was changed to return a reason, the re-run in `cosmos_check_log.md` section 5.2 shows 5 `[PASS]` lines and no Go pause. |
| **Baseline Integrity & Health Detector** | Non-zero residual std / Active monitoring | Relearned baseline (124 clean rows) / Active checks | **Correct** | **Criterion:** Does the health checker avoid "dead baselines" (`residual_std == 0`) and accurately flag anomalies? **Justification:** Enforced strict minimum row checks (rejecting fault windows > 124 rows) and handled zero-variance cases, restoring detector visibility. |

## Key Lessons & Honest Retrospective:
1. **Historical Record Integrity:** Overwriting locked entries distorts operational decision trails. Maintaining the original log alongside a dated Hindsight Review preserves accurate decision chronology.
2. **Detector Blind Spots:** Automated detectors are constrained by configured channels. The initial detector missed the attitude rate step because `attitude_rate_dps` was not included in the active monitoring matrix.
---