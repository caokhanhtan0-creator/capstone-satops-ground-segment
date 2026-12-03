# System Limitations (`LIMITATIONS.md`)

This document consolidates all undetected behaviours, unmodelled physics, single-use evaluation constraints, and `placeholder` / `simulated` assumptions across the repository so no limitation is hidden behind passing tests.

---

## 1. Simulated Mission & Placeholder Parameters

| Area | Current State (`simulated` / `placeholder`) | Cause & Operational Impact |
|---|---|---|
| **Capstone Spacecraft & Orbit (`CAPSTONE_SCOPE.md` §2)** | Uses synthetic stand-in TLE `CAPSTONE-500KM-SSO-STANDIN` (`500.0 km` circular SSO, `97.4018 deg` inclination, `RAAN = 45.0 deg` baseline) over `2026-11-27T00:00:00Z` to `2026-11-28T00:00:00Z`. | No real spacecraft NORAD ID or flight ICD exists for the Capstone mission. Contact counts (`14–17` passes/day) and durations (`94.50–99.00 min/day`) depend on orbital phase (`RAAN = 45, 135, 250 deg`) and are not universal across all geometries. |
| **Telemetry & Link/Buffer Numbers (`CAPSTONE_SCOPE.md` §3)** | Channel ranges (`batt_v 11.40–12.60 V`, `bus_current_a 0.20–2.50 A`, etc.), cadence (`60 s`), downlink rate (`38.4 kbps`), framing efficiency (`0.80`), housekeeping volume (`0.50 MB/day`), imaging rate (`6` images/day × `8.0 MB`), onboard buffer (`128.0 MB`), and TLE staleness threshold (`48 h`) are `placeholder` design numbers. | No manufacturer hardware specification was supplied. All data-budget and queue numbers represent design-level engineering budgets rather than calibrated flight hardware measurements. |
| **Aged-TLE Orbit Drift (`REQ-C2`, `INSTRUCTOR_R1_NOTES.md`)** | `tle_age_hours` is passed as a caller input. `49.0 h` and `1000.0 h` produce the identical `P4a_margin_15s` schedule. | `predict_capstone_windows.py` propagates from the fixed stand-in TLE rather than simulating SGP4 along-track drift growth as a function of TLE age. |

---

## 2. Telemetry & Anomaly Detection Limitations (`capstone/telemetry/`)

| Limitation | Cause & Impact |
|---|---|
| **Sub-threshold gradual drift is missed** | `detector.py` flags drift only when the window slope exceeds the configured threshold (`drift_slope_thresholds`) or values cross `limits.json` nominal bands. Very slow degradation that remains inside nominal bounds over a 4-hour (`240`-step) window is not flagged (`TELEMETRY_COMPONENT.md` §9). |
| **Unmodelled fault families** | `make_data.py` and `detector.py` cover 6 injected fault families (`battery_voltage_sag`, `bus_current_spike`, `solar_panel_degradation`, `attitude_rate_step`, `corrupted_frame_burst`, `counter_stall` / `flatline`). Multi-subsystem cascading failures, bit-flips in unmonitored payload registers, and attitude actuator saturation profiles are not modelled. |
| **Single-use frozen hold-out sets (`ss32-freeze-r1`, `ss32-freeze-r2`)** | Hold-out seeds `301–312` (`holdout_r1_results.csv`) and `401–412` (`holdout_r2_results.csv`) were each run **once** after freezing `detector.py`, `limits.json`, and `thresholds.json`. They must not be re-used for threshold tuning; any future detector change requires fresh hold-out seeds. |
| **Ground-chain burst injection timing (`E6`)** | In `E6` (`seed=104`, `onset=80`), `make_data.py` injects `corrupted_frame_burst` at `01:20Z` when no ground station is in view. In real operations, downlink CRC corruption occurs only during an active ground pass (`GROUND_STATION_STRATEGY.md` Instructor correction #6). |
| **Single telemetry dump per 24-hour integration run** | Stage 6–7 attaches one `240`-step (`4`-hour) onboard trace to the first completed pass ending at least 10 rows after trace start (`PASS-001`, Hanoi `03:47:30Z–03:54:50Z`, delivering `235/240` rows recorded up to LOS). Continuous multi-pass telemetry streaming across all 14 contacts is not modelled (`INTEGRATION_REPORT.md` §8). |

---

## 3. Downlink Queue & Strategy Limitations (`capstone/integration/`)

| Limitation | Cause & Impact |
|---|---|
| **Byte-exact resume instead of discrete `0.25 MB` chunk framing** | `downlink_budget.py` transfers payload **byte-exactly** across passes (`test_integration_review_r1.py` `test_9`). `chunk_size_mb = 0.25` (`placeholder`) is recorded in `downlink_queue_simulated.json` metadata only; enforcing discrete `0.25 MB` framing would discard unused pass-tail remainders and lower delivered MB below `EXPECTED.md`. |
| **No automated retransmission after `ground_chain` bursts** | When Stage 7 classifies a burst as `domain = "ground_chain"`, Stage 5 downlink accounting is not re-run to re-queue corrupted bytes (`GROUND_STATION_STRATEGY.md` Instructor correction #4). |
| **80% buffer capture throttling is design intent only** | The operational rule to throttle imaging from `6` to `2–3` images/day once buffer occupancy reaches `>= 80%` (`102.4 MB`) is documented as operational intent; `downlink_budget.py` does not dynamically alter capture rate (`test_8` verifies FIFO oldest-payload eviction at `24` images/day on a single-day run, whereas "Day 5" overflow is arithmetic extrapolation). |

---

## 4. Live RF Pipeline & AI Assistant Limitations

| Limitation | Cause & Impact |
|---|---|
| **No live LRPT frame was ever decoded (`satops-pipeline/evidence/unattended_run_1/catalogue.jsonl`, `BUILD_NOTES.md`)** | Session 24 recorded `6` unattended METEOR-M2 3 / M2 4 passes on a `Fitipower FC0013` RTL-SDR with an indoor whip antenna; all `6` are `FAILED` (one, `2026-11-20T13:42:01Z`, ended in `capture_timeout` with a partial file). The `2` attended Session 23 passes also gave `0` CADU frames. The cause is not established: tuner gain ceiling, antenna, decode mode and satellite status were not tested one at a time. The pipeline logic is therefore verified only on dry-run and fault tests, not on a good real pass. |

**Hypothesis on `0/8` live LRPT decodes (unmeasured — next test defined):** My best current hypothesis is that the receiver chain lacked sufficient signal-to-noise ratio (`NOSYNC BER 0.41` and `SNR 0.00 dB` in `satops-pipeline/evidence/unattended_run_1/timed_decode_verify.txt`) due to attenuation and multipath from the indoor vertical whip antenna combined with the `Fitipower FC0013` tuner's `19.7 dB` gain ceiling, rather than SatDump failing to read the `.cs16` file. The first test I will run next is an offline re-decode of the existing `METEOR-M2_3_20261121T020850Z` `.cs16` recording with `meteor_m2-x_lrpt_80k` (to rule out a symbol-rate/pipeline mode mismatch at zero cost), followed by a single-variable outdoor pass capture replacing only the indoor whip with a horizontal V-dipole antenna while holding the dongle and gain fixed.

| **Single-frame real beacon baseline (`beacon-decode/`)** | Real spacecraft telemetry verification relies on one decoded CELESTA (ROBUSTA-1U) AX.25 beacon frame from SatNOGS observation `#6357042` (`hexdump_baseline.txt`) evaluated against unverified community sanity limits (`anomaly-assistant/EVALUATION.md` §11). |
| **Offline deterministic fallback in `capstone-v1.0`** | Under the free-tools-only release constraint, Stage 7 invokes `anomaly-assistant/client.py`'s `build_no_key_fallback()` checked by `validate.py` rather than making paid live Anthropic API calls. |
