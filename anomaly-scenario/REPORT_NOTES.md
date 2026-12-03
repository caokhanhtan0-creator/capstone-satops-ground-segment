# Report Notes & Review Feedback Resolution (Round 3)

## 1. Reproducible Detector Execution Commands

To ensure full independent verification and reproducibility in a clean clone, the exact commands and measured outputs are documented below:

### 1.1 Run with Legacy (Pre-Relearn) Baseline: Exactly 1,535 Flags
```bash
python3.11 anomaly-scenario/run_stage1_check.py --baseline health-monitoring/baseline.json | wc -l
# Output: 1536 lines = 1 column-header line + 1,535 flags (dominated by batt_v and bus_current_a false alarms)
# (health_check.py run directly reads health-monitoring/anomalous.csv, not stage1.csv, so it cannot replicate this number)
```

### 1.2 Run with Relearned Baseline (--clean-rows 124): Exactly 63 Flags
```bash
# Step 1: Relearn baseline using verified clean pre-fault telemetry (124 rows)
python3.11 anomaly-scenario/relearn_baseline.py --clean-rows 124 --output anomaly-scenario/baseline_stage1_124.json

# Step 2: Run health detector on stage1.csv and redirect to evidence log
python3.11 anomaly-scenario/run_stage1_check.py > anomaly-scenario/health_check_stage1.log
# Verification:
wc -l anomaly-scenario/health_check_stage1.log
# 73 lines = 9 metadata/separator lines + 1 column-header line + 63 flag rows: 21 large_residual, 40 residual_zscore, 1 step at 02:05:00, 1 trend at 03:31:00; zero on batt_v/bus_current_a
```

### 1.3 Baseline Guardrail Verification (--clean-rows 125 Terminal Rejection)
```bash
python3.11 anomaly-scenario/relearn_baseline.py --clean-rows 125
# Actual Terminal Output:
# Traceback (most recent call last):
#   File "<USER_HOME>/dev/satops-internship/anomaly-scenario/relearn_baseline.py", line 89, in <module>
#     relearn_baseline(args.clean_rows, args.output)
#   File "<USER_HOME>/dev/satops-internship/anomaly-scenario/relearn_baseline.py", line 45, in relearn_baseline
#     raise ValueError("Window contains fault data; shorten --clean-rows.")
# ValueError: Window contains fault data; shorten --clean-rows.
```

### 1.4 Hold-out check on fresh scenarios (new in round 4)
```bash
python3.11 anomaly-scenario/holdout_check.py 60      # output saved in anomaly-scenario/holdout_check.log
```
60 fresh scenarios from `make_scenario.py` (unseeded, random fault family/onset/severity), baseline relearned from the pre-onset rows of each. Result: `battery_degradation` 13/13 detected (median latency 60 min), `solar_attitude_fault` 9/9 (1 min), `stuck_on_load` 16/16 (0 min), `sensor_bias` 8/8 (0 min), `ground_chain_fault` 0/14 (no rule for `rx_snr_db` / `frames_crc_fail`), and 0 flags before onset in all 60 runs. Counts per family vary between runs. Caveat: the clean baseline window uses the key's onset, which a real operator would not know; this tests the detector, not the whole workflow. A hold-out of the Stage 1 incident itself is not possible (it is the one it was tuned on).

## 2. Audit Progress & Comparison Across Rounds

In accordance with Session 20 Part D and Review Feedback Round 2, an independent hostile audit were executed across revision stages. The raw audit outputs are committed in `report_audit.txt` (Round 1) and `report_audit_round2.txt` (Round 2/3).

| Verdict Category | Round 1 Audit (`report_audit.txt` @ `6d86ca4`) | Round 2 Audit (`report_audit_round2.txt` @ caf9a5b) | Notes / Delta |
| :--- | :---: | :---: | :--- |
| **SUPPORTED** | 70 | 85 | Factual claims aligned with primary telemetry and logs |
| **OVERSTATED** | 13 | 4 | Residual narrative statements explained below |
| **UNSUPPORTED** | 10 | 0 | All ungrounded mnemonics and terms eliminated |
| **CONTRADICTED** | 6 | 0 | All threshold, parameter, and citation conflicts resolved |
| **TOTAL EVALUATED** | 99 | 89 | Reduction reflects purging of unsourced text |

*Audit limits (added round 4):* `report_audit_round2.txt` audits the `caf9a5b` text of the report, not the current one; the audit was a read-and-compare exercise and did not re-run any command, so its counts do not prove the commands work. The commands in section 1 were re-run directly in round 4 (63 flags, 1,535 flags, 125-row rejection, hold-out). No audit was repeated on the final text, so no final SUPPORTED/OVERSTATED counts are claimed.

*Audit Context Note:* The reduction in evaluated rows from 99 to 89 and the drop in UNSUPPORTED rows partly reflects the deletion of unsourced text rather than pure hardening of claims. The remaining 4 OVERSTATED rows relate exclusively to post-Stage 1 narrative descriptions (the 06:40 STANDBY mode change and the 09:20 CORRECTIVE_ACTION command), where the raw telemetry and command CSV files are uncommitted external files residing at `~/satops-scenario-key/`.

---

## 3. Review Findings Addressed & Resolved

The following technical corrections were applied in response to the instructor's Round 3 review feedback:
1. **Isolated Stage 1 Baseline:** Committed the Stage 1 relearned baseline under a dedicated path (`anomaly-scenario/baseline_stage1_124.json`) so that running relearn never overwrites the Session 18 baseline in `health-monitoring/`.
2. **Dedicated Stage 1 Check Script:** Added `anomaly-scenario/run_stage1_check.py` to allow running `health_check.run_health_checks` on arbitrary telemetry and baseline files without altering the default behavior of health_check.py.
3. **Reproducible Log with Header:** Regenerated `anomaly-scenario/health_check_stage1.log` with an explicit metadata header (command, baseline, commit, python version) followed by the verified 63 flag rows.
4. **Hindsight Tuning Caveat Disclosed:** Acknowledged in Section 7 Item 1 and in Section 4.3 of `evidence_index.md` that the 1-minute and 87-minute detection latencies were measured after tuning detection rules (`attitude_step_dps 0.03`, `solar_peak_ratio 0.85`) to this specific incident with known onset. Noted that false-alarm susceptibility across fresh seeds remains unverified until evaluated with `evaluate.py`.
5. **Cold-Reader Test Handled Honestly:** Saved the unedited raw cold-reader interaction to cold_reader_transcript.txt. In response to the reader's unclear items:

- Added an explicit note in Section 6 stating that Step 3 cannot be executed on the vehicle until the command packet mnemonic and parameters are formally defined and validated against the ICD.

- Left post-Stage 1 files and Stage 3 command intent discrepancy as documented open questions, since the underlying files reside in the external evaluation directory.

6. **Corrected File Citations & Typos:** Corrected citation pointing to Section 4.3 (now properly identifying `evidence_index.md`), fixed section numbering, and fixed typos (`02:04:00`).

---

## 4. Author's Independent Verification Checks (Session 20 Part D)

### Check 1: Direct Source Verification (Five SUPPORTED Rows Verified by Hand)
1. **02:04:00 Rate Step:** Opened `stages/stage1.csv` at row 124 (`02:04:00`). Confirmed `attitude_rate_dps` steps from 0.008797 to 0.112090 dps.
2. **01:40:00 NO_OP Command:** Opened `stages/command_log_stage1.csv` at row 1. Confirmed string `2026-10-09 01:40:00,NO_OP,SUCCESS`.
3. **Stage 1 Initial Observations:** Ran `git show 197e387:anomaly-scenario/decision_log.md`. Verified verbatim text recording 360/360 large residual flags on `batt_v` and `bus_current_a`.
4. **COSMOS Re-run Output:** Opened `cosmos_check_log.md` Section 5.2. Verified exactly 5 `[PASS]` lines and confirmed absence of any `(SCRIPTRUNNER): User pressed Go` pause lines.
5. **Per-orbit Minimum Battery Voltage:** Recomputed per-orbit minima from `stage1.csv`. Verified values lie between 11.458 V and 11.491 V.

### Check 2: Independent Numerical Recomputation
- **Rate Step:** $\Delta \dot{\theta} = 0.11209029 - 0.00879671 = +0.10329358 \text{ dps} \approx +0.10 \text{ dps}$.
- **Solar Peak Drop 1:** $1 - (2.099733 / 2.585820) = 18.798\%$ drop relative to nominal peak.
- **Solar Peak Drop 2:** $1 - (1.645975 / 2.585820) = 36.346\%$ cumulative drop relative to nominal peak; drop from Orbit 1 peak is $1 - (1.645975 / 2.099733) = 21.610\%$.
- **COSMOS Rehearsal Pass Rate:** Run 1 = $1/5 = 20\%$; Run 2 = $5/5 = 100\%$.

### Check 3: Cold-Reader Test Assessment
A fresh Claude session was provided solely with `ANOMALY_RESPONSE_REPORT.md` (no external context). The full raw transcript is saved in `cold_reader_transcript.txt`. The cold reader successfully identified:

- Vehicle state: not recovered, ongoing attitude pointing anomaly with solar peak degradation.
- Next pass actions: poll telemetry, verify uplink via NOOP, seek Flight Director approval, do not shed bus loads.
- Unclear items identified: missing concrete command mnemonic for Step 3, uncommitted Stage 2/3 CSVs, and Stage 3 command intent discrepancy. These items are now explicitly acknowledged in Section 6.

---

## 5. Answers to Self-Check Questions (Session 20 §7)

### Question 1: Evidence required for "high confidence" and what would lower it to medium?
Justifying high confidence for an attitude pointing anomaly requires cross-subsystem physical correlation: an uncommanded step in body attitude rate (`attitude_rate_dps`) matching a consistent orbital decay in solar array current generation (`solar_current_a`), while electrical power channels (`bus_current_a` steady at 1.20 A, normal battery voltage orbital discharge) definitively rule out internal electrical bus load faults.
The confidence would drop to **Medium** if independent physical confirmation were absent—for instance, if solar current telemetry were unavailable (leaving gyro rate-sensor bias indistinguishable from true physical tumbling), or if telemetry gaps masked bus current behavior during eclipse exits.

### Question 2: Why must the report keep the wrong first diagnosis? How would a future operator use it?
Retaining the initial faulty diagnosis (the 05:42:00 power bus fault) preserves the cognitive reasoning path and exposes the misleading observation: automated alarm bursts triggered by pre-fault orbital profile mismatch rather than physical hardware degradation.
A future operator encountering similar alarm floods will recognize this failure signature, avoid misdiagnosing a healthy electrical bus, and refrain from issuing destructive load-shedding commands that could destabilize a functional vehicle.

### Question 3: What two things are required before repeating "the script was tested and works"?
1. A raw execution output file (such as `cosmos_check_log.md` §5.2) demonstrating every check step passing with verified timestamps, counter deltas, and zero unhandled pauses ("User pressed Go").
2. An explicit statement of test limitations: acknowledging what could not be tested in the loop (specifically, that the attitude dynamics fault exists only as recorded telemetry in a static CSV file and cannot be dynamically replayed inside the OpenSatKit simulation environment).

### Question 4: Flight Director reads for two minutes before a pass—which sections and what decisions?
The Flight Director reads:
1. **Header Block & Section 1 (Summary):** Within 30 seconds, confirms vehicle status (`not recovered`), core diagnosis (attitude pointing fault), and recommended pass actions. Decision: Authorize the real-time pass strategy (poll telemetry, verify uplink via NOOP) and establish hard operational boundaries (forbid electrical bus load-shedding).
2. **Section 5 (Response) & Section 6 (Outcome):** Inn the remaining 90 seconds, reviews procedure sequencing and safety limits. Decision: Approve specific abort thresholds (halt commanding immediately if `CMD_ERROR_COUNT > 0` or telemetry diverges) and establish success criteria for realignment commanding.

## 6. Engineering Provenance & Evaluation Analysis

### Q1: Why does holdout_check.py take the clean baseline window from key.json, and why does that make the result optimistic?
`holdout_check.py` directly reads `onset_minute` from each generated scenario's `key.json` and sets `--clean-rows = onset_minute` when relearning the baseline. In genuine space flight operations, the ground crew does not know the onset time prior to incident triage. This assumption makes the hold-out evaluation optimistic because the detector is guaranteed an untainted, perfectly clean pre-fault training slice, whereas a real operator might inadvertently incorporate early anomalous data into the baseline window if onset estimation is delayed.

### Q2: Why does the detector catch 0 of 14 ground-chain faults, and what single rule would change that?
The health detector in `health_check.py` exclusively monitors space-segment channels (`batt_v`, `bus_current_a`, `solar_current_a`, thermal, and attitude rates). Ground-chain anomalies induce transient RF link attenuation (sudden SNR drops) and frame CRC rejections without altering on-orbit spacecraft hardware states. Because the monitor has no logic inspecting ground receiver telemetry, 100% of ground-chain excursions (0/14) are missed. Implementing a single **RF Link Quality Check** (`anomaly-scenario/ground_chain_rule.py`, `ground_chain_rule.log` — flagging when `rx_snr_db < 6.0 dB` AND `frames_crc_fail > 0` across **10 consecutive 1-minute samples**) closes this gap without triggering on the 3-minute Stage 1 benign burst (`01:20–01:22`). Evaluated as a feasibility check across 60 unseeded runs: 9/9 `ground_chain_fault` detections (median latency 15 min) and 0 pre-onset false alarms.

### Q3: Why can the Stage 1 incident not be used as its own hold-out?
The Stage 1 dataset (`stage1.csv`) cannot serve as an independent hold-out test because the operational rules (`attitude_step_dps = 0.03`, `solar_peak_ratio = 0.85`) and baseline parameters (`clean_rows = 124`) were deliberately tailored and validated against its known failure profile ("tuned on the test answer"). Testing a model against the exact artifact used to derive its thresholds evaluates overfitting rather than true out-of-sample detection generalization.