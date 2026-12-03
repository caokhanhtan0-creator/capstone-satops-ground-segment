# Anomaly Response Report — Session 19 Simulated Anomaly Scenario

- **Incident Identifier:** none assigned [decision_log.md, STAGE 1 contains no identifier field]
- **Author:** khanhtan [git log, commits 197e387 / 944a9fc]
- **Date of Report:** 2026-11-06 [Revised following Round 3 review feedback]
- **Status:** not recovered [decision_log.md, STAGE 3]
- **Final Authoritative Baseline Commit:** 6d245e5 (2026-11-02 12:14:25 +0300, authored by course instructor for section renumbering and code fence closure)

---

## 1. Summary

Observed: step in `attitude_rate_dps` to ~0.11 dps occurred at 2026-10-09 02:04:00, with progressive solar peak current decay [stage1.csv, row 124; decision_log.md, STAGE 2 V3 §1]. Inferred: root cause is an attitude pointing anomaly, inferred from solar peak decay (18.8% then 17.5% of nominal per orbit) while bus channels stayed nominal [decision_log.md, STAGE 2 V3 §1; stage1.csv, rows 119, 211, 308]. Status: not recovered; anomaly persists [decision_log.md, STAGE 3]. Observed: NO_OP link check sent at 01:40:00 [stages/command_log_stage1.csv, row 1]. Observed: CORRECTIVE_ACTION at 09:20:00 produced no telemetry recovery [decision_log.md, STAGE 3]. Next pass operator must poll telemetry via COSMOS, verify uplink via NOOP, and seek Flight Director approval for attitude realignment; do not shed bus loads [decision_log.md, STAGE 2 V3 §4–§6].

---

## 2. Timeline

All incident times are UTC on the incident clock; development and rehearsal dates belong strictly to the evidence index [Session 20 Notes §3.2].

| Incident Time (UTC) | Type | Event | Mark | Source |
| :--- | :--- | :--- | :--- | :--- |
| 2026-10-09 00:00:00 | First flag | Automated health check triggers persistent `large_residual` flags on `batt_v` and `bus_current_a`. | Observed | decision_log.md, STAGE 1 |
| 2026-10-09 00:00:00 | First flag | Flags at t=0 were baseline profile false alarms; physical telemetry was nominal and the true fault was never detected in real time. | Inferred | decision_log.md, STAGE 1, Hindsight Review §1 |
| 2026-10-09 01:20:00 – 01:22:00 | Benign event | `rx_snr_db` drops to 5.0 dB with a burst of 5 `frames_crc_fail` (transient RF link noise; cleared autonomously without operator intervention). | Observed | stage1.csv, rows 80–82; decision_log.md, STAGE 1 |
| 2026-10-09 01:40:00 | Command | `NO_OP` telecommand logged with status `SUCCESS`. Routine link check verification. | Observed | stages/command_log_stage1.csv, row 1 |
| 2026-10-09 02:04:00 | True onset | Step-change in `attitude_rate_dps` from 0.0088 dps to 0.1121 dps. Inception of physical solar peak current degradation. Unmonitored by real-time detector. | Observed | stage1.csv, row 124; decision_log.md, Hindsight Review §2 |
| After the 06:00 data (commit 197e387) | Decision | Operator completes Stage 1 assessment based on telemetry data through 05:59:00 (data age timestamp 06:00:00), confirms ground chain nominal, and decides WAIT. | Observed | decision_log.md, STAGE 1; git log 197e387 |
| After Stage 1 (commit 944a9fc) | Decision | Operator drafts initial Stage 2 plan, mistakenly diagnosing a power bus/load fault with estimated onset at 05:42:00. | Observed | decision_log.md, STAGE 2; git show 944a9fc |
| 2026-10-09 06:40:00 | Command | Mode switch telecommand to `STANDBY` during a benign scheduled maintenance pass. | Observed in decision log narrative | decision_log.md, Hindsight Review §3 [commit 6d245e5] |
| 2026-10-09 09:20:00 | Command | `CORRECTIVE_ACTION` telecommand logged. Later telemetry shows anomaly persisted without recovery. | Observed in decision log narrative | decision_log.md, STAGE 3 [commit 6d245e5] |
| Post-pass review (commit 2fedf7f) | Decision | Following manual multi-column plotting (`plot_stage1.py`), operator revises root cause to attitude pointing fault at 02:04:00. Telemetry shows anomaly ongoing. | Observed | decision_log.md, Hindsight Review §1–§2; STAGE 3; git log 2fedf7f |

---

## 3. Detection and first assessment

- Observed: the automated health check recorded persistent warning flags from 2026-10-09 00:00:00 through 05:59:00 under the pre-relearn baseline [decision_log.md, STAGE 1].
- Observed: `batt_v` and `bus_current_a` triggered 360/360 continuous `large_residual` flags at `OUT_OF_RANGE` severity across Stage 1 [decision_log.md, STAGE 1].
- Observed: `solar_current_a` generated 206 `large_residual` flags extending to 05:31:00, and 8 `residual_zscore` flags [decision_log.md, STAGE 1].
- Observed: `temp_battery_c` and `temp_panel_c` generated `large_residual` and `residual_zscore` flags scattered from the beginning through 05:37 – 05:59 [decision_log.md, STAGE 1].
- Observed: the ground-chain channels `rx_snr_db`, `frames_received` and `frames_crc_fail` showed stable SNR with no systematic frame loss or cascading CRC failures, aside from minor isolated frame bursts [decision_log.md, STAGE 1].
- Inferred: the operator concluded from that check that the ground chain was operating normally and that anomalies originated from spacecraft state or configuration [decision_log.md, STAGE 1].
- Observed: three competing explanations were recorded — baseline/model mismatch, power system anomaly or bus fault, and orbital phase epoch mismatch [decision_log.md, STAGE 1].
- Observed: the separating evidence named at the time was the trajectory of `batt_v` and `bus_current_a` in Stage 2 [decision_log.md, STAGE 1].
- Observed: the Stage 1 preliminary assessment was "Wide-spread deviations observed across power and thermal telemetry channels from telemetry onset (Confidence: Medium)" [git show 197e387, STAGE 1].
- Observed: the Stage 1 decision was WAIT, with no hardware commanding or state changes executed in Stage 1 [decision_log.md, STAGE 1].
- Observed: what the operator recorded as not known was whether the flag flood from 00:00 was a genuine in-flight anomaly or detector profile sensitivity [decision_log.md, STAGE 1].
- Observed: the automated detector did not flag the `attitude_rate_dps` step, because the health-monitoring configuration did not track `attitude_rate_dps` or solar peak trends [decision_log.md, Hindsight Review §1].
- Observed: the fault was found by manual multi-column plotting with `plot_stage1.py` [decision_log.md, Hindsight Review §1].

---

## 4. Diagnosis

### 4.1 First committed diagnosis, word for word

Observed: the earliest committed root-cause statement is in commit 944a9fc, "Add Stage 2 diagnosis and response plan to decision log", 2026-10-23 11:25:34 +0700 [git show 944a9fc]. The text below is reproduced word for word from that commit [git show 944a9fc:anomaly-scenario/decision_log.md]:

> 1. Diagnosis:
> - Root cause: The spacecraft is experiencing a persistent power/load anomaly (or component degradation) causing continuous residual divergence in bus current (`bus_current_a`) and battery voltage (`batt_v`) starting from the initial hours and compounding through Stage 2.
> - Supporting channels & times: `bus_current_a` and `batt_v` triggered 100% continuous `large_residual` flags from 06:00:00 to 08:59:00, accompanied by thermal shifts in `temp_battery_c`.
> - Ruled-out explanations: Ruled out the "Model Mismatch / Baseline Error" hypothesis because the deviations persist and worsen rather than following a stable orbital repetition, and ruled out ground-chain faults due to stable SNR.
> - Identification stage: Stage 2 provided the definitive separation; Stage 1 first flagged the symptom, but Stage 2 confirmed the non-recovering trend. Earlier request for raw battery discharge telemetry could have accelerated this by 1 pass.
>
> 2. Onset Time Estimation:
> - Estimated onset time: `2026-10-09 05:42:00` (coinciding with the sharp initial residual spike observed in late Stage 1).
> - Margin/Drift rate: Voltage/current residual drift rate established at approximately 0.02 units/hour, maintaining a safe operational margin before reaching critical threshold limits.
>
> 3. Urgency & Time-to-Limit Analysis:
> - If no action is taken, the continuous bus current anomaly will accelerate battery depletion, leading to an involuntary entry into SAFE mode within approximately 6.25 hours based on the current discharge trend.

Now known: the root cause is an attitude/pointing control anomaly, not a power/load anomaly [decision_log.md, Hindsight Review §2].
Now known: the onset is 2026-10-09 02:04:00, marked by a step-change in `attitude_rate_dps` from ~0.01 dps to ~0.11 dps, not 05:42:00 [decision_log.md, Hindsight Review §2].
Now known: the power bus channels `bus_current_a` and `batt_v` stayed stable while solar current peaks degraded, which is the opposite of what the first diagnosis asserted [decision_log.md, Hindsight Review §2; decision_log.md, STAGE 2 V3 §1].
Now known: the scorecard records the first Stage 2 plan as Incorrect, with the justification that it pointed to a power bus fault instead of an attitude pointing anomaly [decision_log.md, Evaluation Scorecard Matrix].

### 4.2 Revised diagnosis

Root cause: Spacecraft attitude pointing anomaly causing continuous misalignment relative to the Sun and progressive solar array current degradation across orbital passes [decision_log.md, STAGE 2 V3 §1].

| Claim | Channels & Times Supporting | Competing Explanation Ruled Out |
| :--- | :--- | :--- |
| **Physical off-Sun pointing error** (not rate gyro sensor bias) | `attitude_rate_dps` stepped 0.0088 → 0.1121 dps at 02:04:00 [stage1.csv, rows 123–124]; `solar_current_a` peaks decayed 2.59 A → 2.10 A (03:31) → 1.65 A (05:08) [stage1.csv, rows 119, 211, 308; decision_log.md, STAGE 2 V3 §1]. Drop is 18.8 percentage points of nominal peak in orbit 1, then 17.5 points in orbit 2 (cumulative 36.3% of nominal; or 21.6% relative to orbit 1 peak). | **Attitude rate sensor bias:** A pure gyro rate bias alters rate telemetry without causing physical degradation in solar power generation [decision_log.md, STAGE 2 V3 §1]. |
| **External orientation fault** (not internal power bus / load fault) | `bus_current_a` held nominal at 1.20 A (range 1.17–1.23 A) and per-orbit `batt_v` minimums stayed within 11.458–11.491 V with no bus load surges across Stage 1 [stage1.csv; decision_log.md, STAGE 2 V3 §1, §3]. | **Power bus fault / stuck load:** Ruled out because bus current and battery voltage discharge profiles remained nominal without excessive load draws [decision_log.md, STAGE 2 V3 §1]. |
| **Transient RF noise** (not ground receiver / link failure) | `rx_snr_db` recovered immediately after 01:22:00; zero frame loss and nominal link SNR outside 01:20–01:22 burst [stage1.csv, rows 80–82; decision_log.md, STAGE 1]. | **Ground-chain / Receiver failure:** Ruled out as telemetry downlink cleared autonomously [decision_log.md, STAGE 1]. |

- What Stage 2 added: Analysis of multi-orbit solar peak current decay (~18–19% of nominal per orbit across Stage 1 data) confirmed progressive pointing misalignment, ruling out baseline profile error and rate sensor bias [decision_log.md, STAGE 2 V3 §1; stage1.csv, rows 119, 211, 308].
- Observation that changed diagnosis: Multi-column analog plotting of `attitude_rate_dps` with `plot_stage1.py` revealed the 02:04:00 step-change, correlating directly with solar generation loss while `bus_current_a` remained steady at 1.20 A [decision_log.md, Hindsight Review §1–§2].

---

## 5. Response

### 5.1 Planned steps

- Observed: Step 1 is a read-only telemetry review of `attitude_rate_dps`, `solar_current_a`, `batt_v`, `bus_current_a` and `mode` via COSMOS, without modifying spacecraft state [decision_log.md, STAGE 2 V3 §4].
- Observed: Step 2 is a `CFE_ES NOOP` command via COSMOS to verify uplink command path, with abort if command error counter increments or no response [decision_log.md, STAGE 2 V3 §4].
- Observed: Step 3 is an orientation correction sequence via the Stored Command (`SC`) application, with proving telemetry defined as `attitude_rate_dps` returning to ~0.01 dps and `solar_current_a` peaks recovering toward ~2.59 A, and abort if `CMD_ERROR_COUNT > 0` or telemetry diverges [decision_log.md, STAGE 2 V3 §4].
- Observed: the plan excludes power bus load-shedding and subsystem power-cycling, because `bus_current_a` remains nominal at 1.20 A and isolating bus branches does not remediate an orientation error [decision_log.md, STAGE 2 V3 §5].
- Observed: approval is required from the Flight Director / Spacecraft Operations Manager [decision_log.md, STAGE 2 V3 §6].

### 5.2 Rehearsal on the COSMOS link

- Observed: target system is OpenSatKit / Core Flight System, application `CFE_ES`, interface UDP 1234/1235 [cosmos_check_log.md, §1].
- Observed: uplink link check in `cosmos_check_log.md` §2 records `CMD_VALID_COUNT` incrementing from 1 to 2 with `CMD_ERROR_COUNT` at 0 (initial run; re-run in §5.2 records valid counter incrementing 0 to 1) [cosmos_check_log.md, §2, §5.2].
- Observed: event message read back was `EVS Port1 42/2/CFE_ES 3: No-op command. Versions:cFE 6.7.1.0, OSAL 5.0.1.0, PSP 1.4.0.0` [cosmos_check_log.md, §3].
- Observed: the first attempt failed in execution. `verify_noop()` raised `RuntimeError` and the test used `rescue`; in COSMOS Script Runner the runner intercepted the raised error and paused for "Go", so the `rescue` never ran [cosmos_check_log.md, §4].
- Observed: in that first run, 4 of 5 cases printed `[FAIL] ... accepted normally` and the script ended with `BREAK-IT FAILED` [cosmos_check_log.md, §4; raw console output in cosmos_check_log.md §5.1].
- Observed: the earlier claim that the exception was "trapped via rescue" was wrong [cosmos_check_log.md, §4].
- Observed: the fix changed `verify_noop()` to return an abort reason or `nil` instead of raising, and the break-it branch now evaluates return values for five cases — control healthy, stagnant counter, counter jump +2, error counter +1, counter reset [cosmos_check_log.md, §4; rehearse_response.rb, commit 71ea4aa].
- Observed: in the re-run, raw console output in `cosmos_check_log.md` §5.2 shows 5 `[PASS]` lines, no "User pressed Go" pause, and ends with `BREAK-IT TEST PASSED` [cosmos_check_log.md, §5.2].
- Observed: pass rate was 1 of 5 in the first run and 5 of 5 in the second [cosmos_check_log.md, §5.1, §5.2].
- Observed: the spacecraft attitude pointing fault itself could not be tested or replayed in the loop because the anomaly exists only in a recorded telemetry CSV file, not as a dynamic physical simulation model in OpenSatKit [Session 20 Notes §5.2; make_scenario.py].

### 5.3 Action taken on the vehicle

- Observed: at 2026-10-09 09:20:00 a `CORRECTIVE_ACTION` telecommand was logged [decision_log.md, STAGE 3; raw command_log_stage3.csv is uncommitted, residing at ~/satops-scenario-key/].
- Observed: `attitude_rate_dps` stayed elevated at ~0.11 dps from 09:20:00 through 11:59:00 (end of Stage 3 telemetry window) [decision_log.md, STAGE 3].
- Observed: `solar_current_a` orbital peaks continued to decay with no recovery [decision_log.md, STAGE 3].
- Observed: `bus_current_a` stayed at ~1.20 A and `batt_v` stayed within orbital limits [decision_log.md, STAGE 3].
- Inferred: the command log entry acts as a timestamped label under scenario generation mechanics in `make_scenario.py`, and the fault model keeps running to the end of the dataset [decision_log.md, STAGE 3].

---

## 6. Outcome and open questions

- Observed: status at the last telemetry sample (2026-10-09 11:59:00, representing the 12:00:00 data block) is that the attitude anomaly persists — `attitude_rate_dps` ~0.11 dps and solar peaks decaying [decision_log.md, STAGE 3].
- Observed: the corrective command produced no physical change or normalization on the vehicle [decision_log.md, STAGE 3].
- Observed: power bus parameters remained unchanged at the last sample [decision_log.md, STAGE 3].
- Observed: the initial detector flagged `batt_v` and `bus_current_a`, which stayed healthy, and missed `attitude_rate_dps`, which carried the fault [decision_log.md, STAGE 1, Hindsight Review §1].
- Observed: the first committed onset estimate (05:42:00) was wrong by comparison with the revised onset of 02:04:00 [git show 944a9fc; decision_log.md, Hindsight Review §2].
- Observed: the first rehearsal run of the abort logic failed, and the earlier written claim about `rescue` was wrong [cosmos_check_log.md, §4].
- Open question: Step 3 of the planned response (attitude realignment via Stored Command) currently lacks a concrete command packet mnemonic and parameter definition in the flight operations database. It cannot be executed on the vehicle until the command structure is formally defined and validated against the subsystem ICD [decision_log.md, STAGE 2 V3 §4].
- Open question: what specific housekeeping channels (`attitude_rate_dps`, `solar_current_a`, `batt_v`, `bus_current_a`, `mode`) will confirm controller recovery during realignment on subsequent passes [decision_log.md, STAGE 2 V3 §4]. Settling observation: receipt and inspection of housekeeping telemetry frame via COSMOS on the next pass.
- Open question: at what point ongoing solar generation decay will force net battery discharge [decision_log.md, STAGE 2 V3 §3]. Settling observation: tracking orbit-minimum `batt_v` for sustained downward trend [decision_log.md, STAGE 2 V3 §3].
- Open question: discrepancy between the earlier Stage 3 note ("command intended to isolate anomalous bus load") and STAGE 2 V3 §5 (load-shedding excluded) [git show 2fedf7f:anomaly-scenario/decision_log.md, STAGE 3 & DEBRIEF; decision_log.md, STAGE 2 V3 §5]. Settling observation: inspection of raw command packet definition associated with `CORRECTIVE_ACTION`.

---

## 7. Lessons and Follow-up Actions

| Action Item | Operational Evidence & Performance Data | Target Location (Where) | Verification Criterion (How to know it worked) |
| :--- | :--- | :--- | :--- |
| **1. Detector Performance & Tuning Caveat** | Detection delay measured after tuning rules on this specific incident: `attitude_step_rule` fired at 02:05:00 (1 min post-onset) and `solar_peak_trend_rule` fired at 03:31:00 (87 min post-onset). Note: Thresholds were configured knowing the fault shape; performance was then evaluated across 60 fresh scenarios (`holdout_check.py`, `holdout_check.log` — one 60-run sample, counts per family vary between runs): 0 flags before onset in all 60, every battery/solar/bus-load/sensor-bias scenario detected, and 0 of 14 ground-chain scenarios detected. The invariant findings across runs are 0 pre-onset flags and 0 ground-chain detections. | `health-monitoring/health_check.py; health-monitoring/thresholds.json` | Running `python3.11 anomaly-scenario/run_stage1_check.py` on `stage1.csv` with `baseline_stage1_124.json` outputs exactly 63 flags total (21 large residual, 40 residual z-score, 1 step, 1 trend) with 0 false alarms on batt/bus [anomaly-scenario/health_check_stage1.log]. |
| **2. Baseline Learning Window Guardrail** | Enforce pre-fault data window cutoff to reject fault data during baseline derivation. | `anomaly-scenario/relearn_baseline.py` | Running `python3.11 anomaly-scenario/relearn_baseline.py --clean-rows 125` fails with `ValueError: Window contains fault data; shorten --clean-rows.` due to `ATT_STEP_LIMIT = 0.05 dps`, proving fault data rejection [terminal test output]. |
| **3. Operational Script Abort Standard** | Mandate verification functions in COSMOS return abort reason strings rather than raising unhandled exceptions. | `anomaly-scenario/rehearse_response.rb` | Script Runner executes the full abort matrix without pausing for manual intervention and cleanly outputs 5 `[PASS]` execution lines [cosmos_check_log.md, §5.2]. |
| **4. Link-Layer Monitoring Gap** | Identified monitoring gap: Detector currently lacks automated threshold rules for `rx_snr_db` and `frames_crc_fail`. Proposed thresholds (SNR < 6.0 dB, CRC fail > 3 frames) derive from a single transient event (rows 80–82) and lack false-alarm verification against nominal SNR distributions. Measured gap: the detector caught 0 of 14 ground-chain faults in the hold-out run (one 60-run sample) [holdout_check.log]. | Proposal (no owner assigned yet; target: `health-monitoring/health_check.py`) | Threshold rule flags RF link degradation excursions automatically without manual ground-chain triage [stage1.csv, rows 80–82]. |
| **5. Anomaly Diagnosis Procedure** | Require multi-channel analog plotting of attitude and solar telemetry prior to diagnosing power bus anomalies. | Proposal (operational recommendation; no owner assigned yet) | Operations checklist mandates visual inspection of attitude rates and solar peak trends verified by operator sign-off prior to proposing bus load commands [decision_log.md, Key Lessons & Honest Retrospective, item 2]. |

---

## 8. Evidence index

| Source File | Commit | Date (Development) | What it supports here |
| :--- | :--- | :--- | :--- |
| `anomaly-scenario/decision_log.md` | 197e387 | 2026-10-23 11:23:07 +0700 | First STAGE 1 entry: flag counts, ground-chain check, three explanations, WAIT decision, Medium confidence [git show 197e387] |
| `anomaly-scenario/decision_log.md` | 944a9fc | 2026-10-23 11:25:34 +0700 | First committed diagnosis quoted in §4.1: power/load anomaly, onset 05:42:00, 0.02 units/hour drift, ~6.25 hours to SAFE mode [git show 944a9fc] |
| `anomaly-scenario/decision_log.md` | 2fedf7f | 2026-10-27 16:06:35 +0700 | Revised diagnosis: attitude/pointing anomaly at 02:04:00, solar peak decay, nominal power bus and battery swings [git show 2fedf7f] |
| `anomaly-scenario/decision_log.md` | 6d245e5 | 2026-11-02 12:14:25 +0300 | Final authoritative baseline: STAGE 1, STAGE 2 V3, STAGE 3, debrief, scorecard (authored by instructor; commit stamped +0300) [git log] |
| `anomaly-scenario/cosmos_check_log.md` | fbb9d3c | 2026-10-30 12:33:36 +0700 | First rehearsal run, Script Runner pause, 4 of 5 cases failed [cosmos_check_log.md §5.1] |
| `anomaly-scenario/cosmos_check_log.md` | 71ea4aa | 2026-11-02 10:07:50 +0700 | Re-run raw console output with 5 `[PASS]` lines and no Go pause [git show 71ea4aa:anomaly-scenario/cosmos_check_log.md] |
| `anomaly-scenario/cosmos_check_log.md` | 6d245e5 | 2026-11-02 12:14:25 +0300 | Section renumbering to 5.1 / 5.2 and raw log fence formatting [git show 6d245e5] |
| `anomaly-scenario/stages/command_log_stage1.csv` | ef7d79b | 2026-10-23 11:28:47 +0700 | Single row `2026-10-09 01:40:00,NO_OP,SUCCESS` [`stages/command_log_stage1.csv`, row 1] |
| `anomaly-scenario/stages/stage1.csv` | ef7d79b | 2026-10-23 11:28:47 +0700 | Raw telemetry (360 samples): 01:20 CRC burst (rows 80–82); 02:04:00 rate step (row 124); solar current decay [stage1.csv] |
| `anomaly-scenario/baseline_stage1_124.json` | `1ebdf53` | 2026-11-06 | Dedicated Stage 1 baseline generated with `--clean-rows 124` [anomaly-scenario/baseline_stage1_124.json] |
| `anomaly-scenario/health_check_stage1.log` | `1ebdf53` | 2026-11-06 | Measured detector output on stage1.csv: 63 flags total, generated via `python3.11 anomaly-scenario/run_stage1_check.py` [health_check_stage1.log] |
| `anomaly-scenario/rehearse_response.rb` | 71ea4aa | 2026-11-02 10:07:50 +0700 | Rehearsal script returning abort strings for five cases [git show 71ea4aa] |
| `anomaly-scenario/relearn_baseline.py` | b1336ad | 2026-10-30 11:43:42 +0700 | Baseline relearning utility enforcing 95 <= clean_rows <= 360 and ATT_STEP_LIMIT = 0.05 dps [git show b1336ad] |

### Derivations and Numerical Provenance
1. **Attitude Rate Step Magnitude ($\Delta \dot{\theta}$):** $\Delta \dot{\theta} = 0.112090 \text{ dps (02:04:00)} - 0.008797 \text{ dps (02:03:00)} = +0.103293 \text{ dps} \approx 0.10 \text{ dps}$ [stage1.csv, rows 123–124].
2. **Solar Peak Degradation Rate:** Orbit 0 nominal peak = 2.5858 A (01:59:00); Orbit 1 post-fault peak = 2.0997 A (03:31:00, $-18.8\%$ relative to nominal peak); Orbit 2 post-fault peak = 1.6460 A (05:08:00, cumulative $-36.3\%$ relative to nominal peak, or $-21.6\%$ relative to Orbit 1 peak). Linear decay rate $\approx 18\text{--}19\%$ of nominal per 95-minute orbit [stage1.csv, rows 119, 211, 308].
3. **Rehearsal Pass Rate:** First run passed 1/5 ($20\%$) due to runner pause; second run passed 5/5 ($100\%$) after procedure modification [cosmos_check_log.md, §5.1, §5.2].