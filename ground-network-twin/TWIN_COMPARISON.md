# Ground Network Digital Twin — Policy Comparison Report (Session 30)

All quantitative results in this report are extracted strictly from the committed files in `ground-network-twin/` (`RULES.md`, `scenarios/scenarios.json`, `results/results_table.csv`, `results/results_summary.json`, and `results/logs/*.json`) and `fleet-scheduling/windows.csv`.

---

## 1. Digital Twin Architecture & Rules (`ground-network-twin/RULES.md`)

This specification defines the entities, reservation life cycle, rejection rules, simulated clock, failure modes, prediction-error formula, explicit assumptions, and required unit tests for `ground-network-twin/twin.py` **before** any implementation code is written.

---

## 1. Core Entities

1. **Simulated Clock (`SimulatedClock`):**
   - Tracks simulation time `now_s` in elapsed seconds from the 24-hour scenario epoch `2026-11-25T00:00:00Z` (`0.0 s` to `86400.0 s` = `1440.0 min`).
   - Advances monotonically via explicit `advance_to(target_s)` or `step(delta_s)` calls; backward time travel raises `ValueError`.
2. **Ground Station (`Station`):**
   - Represents a physical ground site (`Hanoi`, `Nairobi`, `Svalbard` from `fleet-scheduling/windows.csv`).
   - Attributes: `name`, `antennas` (default `1` steerable antenna per station — **ASSUMPTION**), `status` (`ONLINE` or `OFFLINE`), `setup_time_s`, and `teardown_time_s`.
3. **Satellite (`Satellite`):**
   - Represents a spacecraft in the fleet (`METEOR-M2 3`, `METEOR-M2 4`, `NOAA 19`, `NOAA 20 (JPSS-1)`, `ISS (ZARYA)` from `fleet-scheduling/windows.csv`).
   - Attributes: `name`, `downlink_rate_mbps`, `max_pass_backlog_mb`, `priority_weight`, `undelivered_data_mb`, and `oldest_undelivered_created_s` (tracks age of oldest undelivered data for end-of-day latency measurement).
4. **Contact Window (`ContactWindow`):**
   - Predicted pass opportunity loaded from `fleet-scheduling/windows.csv` (`satellite`, `station`, `start_utc`, `end_utc`, `max_el_deg`) converted to simulation offsets `start_s` and `end_s`.
5. **Reservation (`Reservation`):**
   - An antenna booking for a specific `(satellite, station, antenna_id, start_s, end_s)` with `setup_time_s`, `teardown_time_s`, `requested_at_s`, `state`, `rejection_reason` (if rejected), `failure_time_s` (if failed), `usable_time_s`, `delivered_data_mb`, and `delivered_data_mbit`.
6. **Event Log (`EventLogEntry`):**
   - Append-only chronological record of every reservation state transition, rejection, station outage, and cancellation, stamped with `sim_time_s` and `sim_time_utc`.

---

## 2. Reservation Life Cycle

Every reservation follows a deterministic state machine where **every state transition is logged with the simulated time**:

```text
REQUESTED ──┬──(validation fails)──> REJECTED (terminal; logs broken rule)
            │
            └──(validation passes)─> RESERVED ──┬──(cancelled before completion)──> CANCELLED (terminal)
                                                │
                                                ├──(station OFFLINE at/before start)──> FAILED (terminal)
                                                │
                                                └──(clock reaches start_s & station ONLINE)──> EXECUTING
                                                                                                   │
                                                     ┌──(station goes OFFLINE at t_fail < end_s)───┴──> FAILED (terminal; partial data)
                                                     │
                                                     └──(clock reaches end_s while ONLINE)────────────> COMPLETED (terminal)

```

* **`REQUESTED`:** Created when `request_reservation(...)` is called at `now_s`.
* **`REJECTED`:** Validation failed; reservation does not occupy antenna resources, and the rejection reason explicitly names the broken rule.
* **`RESERVED`:** Accepted and queued on the station antenna.
* **`EXECUTING`:** Active downlink when `now_s >= start_s` and the station is `ONLINE`.
* **`COMPLETED`:** Pass finished normally at `end_s` while the station remained `ONLINE`.
* **`FAILED`:** Pass aborted because the assigned station was `OFFLINE` at pass start or went `OFFLINE` during execution at `t_fail`.
* **`CANCELLED`:** Cancelled prior to completion. **Idempotency rule:** Calling `cancel_reservation(res_id)` on an already `CANCELLED` reservation is a safe no-op—it does not raise an exception and does not append any new entry to the event log.

---

## 3. Rejection Rules (Never Silent)

Whenever the twin rejects a reservation, it transitions the request to `REJECTED` and returns/logs a structured reason naming the exact rule broken:

1. **`OVERLAP_RULE`:** An antenna serves at most one satellite at a time. A reservation occupies the antenna over the half-open interval `[start_s - setup_time_s, end_s + teardown_time_s)`. If this interval intersects `[r.start_s - r.setup_time_s, r.end_s + r.teardown_time_s)` of any existing `RESERVED` or `EXECUTING` reservation on the same `(station, antenna_id)`, reject with `OVERLAP_RULE`.
2. **`LEAD_TIME_RULE`:** A reservation requires advance lead time `lead_time_s` before pass start. If `start_s - now_s < lead_time_s`, reject with `LEAD_TIME_RULE`.
3. **`INVALID_WINDOW_RULE`:** If `end_s <= start_s` or `start_s < now_s`, reject with `INVALID_WINDOW_RULE`.
4. **`UNKNOWN_STATION_RULE`:** If `station` is not registered in the twin, reject with `UNKNOWN_STATION_RULE`.
5. **`UNKNOWN_SATELLITE_RULE`:** If `satellite` is not registered in the twin, reject with `UNKNOWN_SATELLITE_RULE`.

---

## 4. Failure Types & Prediction-Error Formula

### 4.1 Failure Modes

1. **Station Outage (`STATION_OUTAGE`):** A station transitions from `ONLINE` to `OFFLINE` at `t_fail` (either via immediate `inject_station_outage(station, start_s, end_s)` or scheduled outage events processed as the clock advances):
* Any `EXECUTING` reservation at that station immediately transitions to `FAILED` at `t_fail`, delivers only the data accumulated prior to `t_fail`, and logs `t_fail`.
* Any `RESERVED` reservation whose pass window falls while the station is `OFFLINE` transitions to `FAILED` when the clock reaches its pass window (unless cancelled/replanned beforehand).


2. **Prediction Error (`PREDICTION_ERROR`):** Each window can experience a symmetric boundary prediction error $e \ge 0$ seconds at each end (late acquisition by $e$ seconds and early loss of signal by $e$ seconds).
3. **Reservation Cancellation (`RESERVATION_CANCELLED`):** Active `RESERVED` bookings cancelled during dynamic replanning.

### 4.2 Usable Time & Delivered Data Formula

Let:

* $D_{\text{pred}} = \text{end\_s} - \text{start\_s}$ be the predicted pass duration (seconds),
* $e \ge 0$ be the prediction error in seconds at each end,
* $T_{\text{setup}} \ge 0$ be the setup time (seconds),
* $R_{\text{Mbps}} > 0$ be the satellite downlink rate (Mbit/s),
* $B_{\text{MB}} \ge 0$ be the available onboard data backlog (MB, where $1\text{ MB} = 8\text{ Mbit}$).

For a pass that completes without station outage:


$$T_{\text{usable}} = \max\bigl(0.0,\; D_{\text{pred}} - 2e - T_{\text{setup}}\bigr)$$

If a station fails mid-pass at $t_{\text{fail}} \in (\text{start\_s}, \text{end\_s})$, actual signal reception stops at $t_{\text{fail}}$ (bounded above by $\text{end\_s} - e$), so:


$$T_{\text{usable, partial}} = \max\bigl(0.0,\; \min(D_{\text{pred}} - 2e,\; t_{\text{fail}} - \text{start\_s} - e) - T_{\text{setup}}\bigr)$$

Delivered data volume:


$$\text{Data}_{\text{Mbit}} = \min\bigl(8.0 \times B_{\text{MB}},\; T_{\text{usable}} \times R_{\text{Mbps}}\bigr), \qquad \text{Data}_{\text{MB}} = \frac{\text{Data}_{\text{Mbit}}}{8.0}$$

---

## 5. Explicit Assumptions (`CONFIG` in `twin.py`)

All numeric parameters below are **simplified engineering assumptions** stored in `CONFIG` at the top of `ground-network-twin/twin.py`:

* **`antennas_per_station = 1`** (ASSUMPTION): One steerable antenna per ground station (`Hanoi`, `Nairobi`, `Svalbard`).
* **`default_setup_time_s = 0.0` & `default_teardown_time_s = 0.0**` (ASSUMPTION): Zero turnaround time in baseline runs so `S1` normal-day runs match Session 28 `scheduler.py` (`setup_teardown_s = 0.0`) identically; non-zero setup/margin values are explicitly passed in unit tests and `P4` margin policies.
* **`default_lead_time_s = 60.0`** (ASSUMPTION): `1 minute` (`60 s`) minimum advance notice required before pass start when submitting a reservation.
* **`default_prediction_error_s = 0.0`** (ASSUMPTION): Zero boundary error in baseline `S1`; scenarios `S4` (`20.0 s`) and `S5` (`10.0 s`) inject explicit errors.
* **`downlink_rate_mbps` & `max_pass_backlog_mb` & `priority_weight**` (ASSUMPTION): Matched directly to Session 28 `fleet-scheduling/scheduler.py` (`METEOR-M2 3`: `1.20 Mbps`, `120 MB`, weight `1.2`; `METEOR-M2 4`: `1.20 Mbps`, `120 MB`, weight `1.2`; `NOAA 19`: `0.67 Mbps`, `80 MB`, weight `1.0`; `NOAA 20 (JPSS-1)`: `2.00 Mbps`, `180 MB`, weight `1.1`; `ISS (ZARYA)`: `0.50 Mbps`, `40 MB`, weight `0.8`).
* **`initial_backlog_mb` & `data_generation_rate_mb_per_hour**` (ASSUMPTION): Used solely to track oldest undelivered data age (latency) at the end of the 24-hour horizon (`200.0 MB` initial backlog generated at `t = 0.0 s`, plus periodic `50.0 MB` telemetry/payload batches every `6 hours` if prior backlog was cleared).

---

## 6. Mandatory Verification Tests (`ground-network-twin/tests/test_twin.py`)

Before trusting the digital twin, `pytest` must pass all of the following test cases:

1. **Overlapping reservations on one antenna (`test_overlap_rejection`):** Booking two overlapping passes on the same station/antenna rejects the second with `OVERLAP_RULE`.
2. **Lead-time violation (`test_lead_time_rejection`):** Requesting a pass that starts sooner than `lead_time_s` after the simulated clock `now_s` rejects the request with `LEAD_TIME_RULE`.
3. **Prediction-error & setup formula (`test_prediction_error_and_setup_formula`):** A `600 s` window with `e = 20 s`, `setup = 30 s`, and `rate = 1.0 Mbit/s` delivers exactly `530.0 s` usable time and `530.0 Mbit` (`66.25 MB`).
4. **Mid-pass station outage (`test_station_failure_mid_pass`):** When a station fails during an executing pass at `t_fail`, the reservation transitions to `FAILED`, delivers only the partial data accumulated before `t_fail`, and records `t_fail` in the event log.
5. **Idempotent double cancellation (`test_double_cancel_idempotent`):** Cancelling an active reservation twice succeeds without raising an error, keeps state `CANCELLED`, and leaves the event log completely unchanged on the second call.
6. **Full nominal lifecycle & CSV loading (`test_nominal_lifecycle_and_windows_csv`):** Verifies `REQUESTED -> RESERVED -> EXECUTING -> COMPLETED` transitions, non-conflicting adjacent passes, and loading all `83` contact windows from `fleet-scheduling/windows.csv`.

---

## 2. Fixed Scenario Definitions (`ground-network-twin/scenarios/scenarios.json`)

Scenarios `S1`–`S5` were fixed before running any experiment. Following review feedback (`F12`), three unseen validation scenarios (`S6_error_10s`, `S7_error_30s`, and `S8_greedy_trap_pattern`) were added to test smaller/larger boundary errors (`10 s` and `30 s`) and triple-straddling `W1/W2/W3` window patterns **without modifying any policy logic or safety margins**:

| Scenario ID | Group | Name | Prediction Error $e$ (Each End) | Outage / Urgent / Window Input |
|---|---|---|---|---|
| `S1_normal_day` | `original` | S1 Normal Day | `0.0 s` | Nominal `fleet-scheduling/windows.csv` |
| `S2_outage` | `original` | S2 Station Outage | `0.0 s` | `Svalbard` offline `[28800.0s, 57600.0s)` |
| `S3_urgent_request` | `original` | S3 Urgent Request | `0.0 s` | `METEOR-M2 4` at `35400.0s` (`+400.0 MB`, cap `250.0 MB`, weight `3.5`) |
| `S4_prediction_error` | `original` | S4 Prediction Error (20 s) | `20.0 s` | Nominal `fleet-scheduling/windows.csv` |
| `S5_combined` | `original` | S5 Combined Stress | `10.0 s` | `Svalbard` offline `[28800.0s, 57600.0s)`; `METEOR-M2 4` at `35400.0s` (`+400.0 MB`, cap `250.0 MB`, weight `3.5`) |
| `S6_error_10s` | `post_review_new` | S6 Prediction Error (10 s) | `10.0 s` | Nominal `fleet-scheduling/windows.csv` |
| `S7_error_30s` | `post_review_new` | S7 Prediction Error (30 s) | `30.0 s` | Nominal `fleet-scheduling/windows.csv` |
| `S8_greedy_trap_pattern` | `post_review_new` | S8 Greedy-Trap Window Pattern | `0.0 s` | Window file `ground-network-twin/scenarios/s8_greedy_trap_windows.csv` |

---

## 3. Experiment Results Table (`ground-network-twin/results/results_table.csv` & `results_summary.json`)

Every metric below comes directly from the twin's event log (`results/logs/<scenario>__<policy>.json`) and is aggregated in `ground-network-twin/results/results_table.csv`:
- **`Polar Latency (min)` (`polar_fleet_latency_min`):** Oldest undelivered data age at `t = 86400 s` across the 4 active polar science satellites (`METEOR-M2 3`, `METEOR-M2 4`, `NOAA 19`, `NOAA 20 (JPSS-1)`), separating actionable scheduling differences from `ISS (ZARYA)` (`iss_latency_min = 1440.00` in all runs because `ISS` has only `5` passes/day for `200 MB`).
- **`Real Changed` (`real_reservations_changed`):** Symmetric difference $|P_{\text{before}} \triangle P_{\text{after}}|$ between active future reservation sets before and after each replan event (counting only reservations truly added or removed, rather than bookings cancelled and re-booked identically in `raw_cancellations_and_rebookings`).

| Scenario (`results_table.csv`) | Policy (`results_table.csv`) | Data (MB) | Value | Served | Failed | Polar Latency (min) | Real Changed |
|---|---|---|---|---|---|---|---|
| `S1_normal_day` | `P1_count_first` | `4963.09` | `5636.69` | `70` | `0` | `0.00` | `0` |
| `S1_normal_day` | `P2_value_first` | `5702.11` | `6384.65` | `70` | `0` | `0.00` | `0` |
| `S1_normal_day` | `P3_best_value` | `5702.11` | `6384.65` | `70` | `0` | `0.00` | `0` |
| `S1_normal_day` | `P4a_margin_15s` | `5548.89` | `6217.64` | `73` | `0` | `0.00` | `0` |
| `S1_normal_day` | `P4b_margin_30s` | `5211.66` | `5839.75` | `73` | `0` | `0.00` | `0` |
| `S1_normal_day` | `P5_best_value_replan` | `5702.11` | `6384.65` | `70` | `0` | `0.00` | `0` |
| `S2_outage` | `P1_count_first` | `3598.49` | `4064.82` | `54` | `16` | `0.00` | `0` |
| `S2_outage` | `P2_value_first` | `4145.70` | `4630.56` | `54` | `16` | `0.00` | `0` |
| `S2_outage` | `P3_best_value` | `4145.70` | `4630.56` | `54` | `16` | `0.00` | `0` |
| `S2_outage` | `P4a_margin_15s` | `3980.04` | `4442.86` | `56` | `17` | `0.00` | `0` |
| `S2_outage` | `P4b_margin_30s` | `3726.35` | `4159.47` | `56` | `17` | `0.00` | `0` |
| `S2_outage` | `P5_best_value_replan` | `4090.76` | `4575.62` | `53` | `0` | `0.00` | `43` |
| `S3_urgent_request` | `P1_count_first` | `4963.09` | `7461.40` | `70` | `0` | `0.00` | `0` |
| `S3_urgent_request` | `P2_value_first` | `5702.11` | `7766.72` | `70` | `0` | `0.00` | `0` |
| `S3_urgent_request` | `P3_best_value` | `5702.11` | `7766.72` | `70` | `0` | `0.00` | `0` |
| `S3_urgent_request` | `P4a_margin_15s` | `5548.89` | `7717.01` | `73` | `0` | `0.00` | `0` |
| `S3_urgent_request` | `P4b_margin_30s` | `5211.66` | `7235.62` | `73` | `0` | `0.00` | `0` |
| `S3_urgent_request` | `P5_best_value_replan` | `5577.56` | `8091.59` | `70` | `0` | `0.00` | `4` |
| `S4_prediction_error` | `P1_count_first` | `4560.79` | `5180.99` | `70` | `0` | `0.00` | `0` |
| `S4_prediction_error` | `P2_value_first` | `5266.96` | `5897.20` | `70` | `0` | `0.00` | `0` |
| `S4_prediction_error` | `P3_best_value` | `5266.96` | `5897.20` | `70` | `0` | `0.00` | `0` |
| `S4_prediction_error` | `P4a_margin_15s` | `5436.48` | `6091.68` | `73` | `0` | `0.00` | `0` |
| `S4_prediction_error` | `P4b_margin_30s` | `5211.66` | `5839.75` | `73` | `0` | `0.00` | `0` |
| `S4_prediction_error` | `P5_best_value_replan` | `5266.96` | `5897.20` | `70` | `0` | `0.00` | `0` |
| `S5_combined` | `P1_count_first` | `3444.04` | `4846.66` | `54` | `16` | `720.00` | `0` |
| `S5_combined` | `P2_value_first` | `3980.83` | `5402.23` | `54` | `16` | `720.00` | `0` |
| `S5_combined` | `P3_best_value` | `3980.83` | `5402.23` | `54` | `16` | `720.00` | `0` |
| `S5_combined` | `P4a_margin_15s` | `3980.04` | `5374.70` | `56` | `17` | `720.00` | `0` |
| `S5_combined` | `P4b_margin_30s` | `3726.35` | `5018.86` | `56` | `17` | `850.00` | `0` |
| `S5_combined` | `P5_best_value_replan` | `3927.56` | `5348.97` | `53` | `0` | `720.00` | `43` |
| `S6_error_10s` | `P1_count_first` | `4761.94` | `5408.84` | `70` | `0` | `0.00` | `0` |
| `S6_error_10s` | `P2_value_first` | `5484.53` | `6140.92` | `70` | `0` | `0.00` | `0` |
| `S6_error_10s` | `P3_best_value` | `5484.53` | `6140.92` | `70` | `0` | `0.00` | `0` |
| `S6_error_10s` | `P4a_margin_15s` | `5548.89` | `6217.64` | `73` | `0` | `0.00` | `0` |
| `S6_error_10s` | `P4b_margin_30s` | `5211.66` | `5839.75` | `73` | `0` | `0.00` | `0` |
| `S6_error_10s` | `P5_best_value_replan` | `5484.53` | `6140.92` | `70` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P1_count_first` | `4359.64` | `4953.14` | `70` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P2_value_first` | `5049.38` | `5653.47` | `70` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P3_best_value` | `5049.38` | `5653.47` | `70` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P4a_margin_15s` | `5211.66` | `5839.75` | `73` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P4b_margin_30s` | `5211.66` | `5839.75` | `73` | `0` | `0.00` | `0` |
| `S7_error_30s` | `P5_best_value_replan` | `5049.38` | `5653.47` | `70` | `0` | `0.00` | `0` |
| `S8_greedy_trap_pattern` | `P1_count_first` | `1084.50` | `1257.75` | `16` | `0` | `1440.00` | `0` |
| `S8_greedy_trap_pattern` | `P2_value_first` | `844.50` | `903.75` | `10` | `0` | `1440.00` | `0` |
| `S8_greedy_trap_pattern` | `P3_best_value` | `1084.50` | `1257.75` | `16` | `0` | `1440.00` | `0` |
| `S8_greedy_trap_pattern` | `P4a_margin_15s` | `1021.09` | `1183.91` | `16` | `0` | `1440.00` | `0` |
| `S8_greedy_trap_pattern` | `P4b_margin_30s` | `957.68` | `1110.08` | `16` | `0` | `1440.00` | `0` |
| `S8_greedy_trap_pattern` | `P5_best_value_replan` | `1084.50` | `1257.75` | `16` | `0` | `1440.00` | `0` |

### Sanity Check Verification (`ground-network-twin/results/results_summary.json`)
- **Policy 1 vs. Policy 2 served count on `S1_normal_day`:** `P1_count_first` serves `70` windows vs. `P2_value_first` `70` windows (`p1_vs_p2_served_ok = true`).
- **Policy 3 vs. Policy 2 value on `S1_normal_day`:** `P3_best_value` achieves `6384.65` vs. `P2_value_first` `6384.65` (`p3_vs_p2_value_ok = true`).
- **Exact match with Session 28 `fleet-scheduling/scheduler.py` on `S1_normal_day`:** `exact_match_with_session28_scheduler_on_s1 = true` (`5702.11 MB` delivered data and `6384.6485` total value for `P3_best_value`).
- **Unseen `S8_greedy_trap_pattern` separation:** `s8_separates_dp_from_greedy = true` (`P3_best_value` delivers `1084.50 MB` / `1257.75` value across `16` passes vs. `P2_value_first` `844.50 MB` / `903.75` value across `10` passes).

---

## 4. Part D Analysis & Answers (`results_table.csv` & `results/logs/*.json`)

### 4.1 Which policy wins on a normal day (`S1_normal_day`)?
- **`P3_best_value` (Weighted Interval DP)**—tied with `P2_value_first` and `P5_best_value_replan`—wins on `S1_normal_day` (`results_table.csv`), delivering **`5702.11 MB`** and **`6384.65`** total weighted value across **`70`** served passes (`0` failures, `0` changes, `0.00 min` polar fleet latency). `P1_count_first` also serves `70` passes but achieves only **`4963.09 MB`** (`5636.69` value) because earliest-finish favors shorter passes over higher-rate `NOAA 20 (JPSS-1)` passes (`2.00 Mbps`). Trimming margins on a zero-error day (`P4a_margin_15s` and `P4b_margin_30s`) unlocks `73` non-overlapping passes by breaking boundary overlaps, but discards `15 s` or `30 s` of usable signal on every pass, reducing delivered data to `5548.89 MB` and `5211.66 MB`.

### 4.2 Which policy loses the most when predictions are wrong (`S4_prediction_error`, $e = 20\text{ s}$)?
- **Important tie & metric distinction (`F10`):** On both `S1_normal_day` and `S4_prediction_error`, **`P2_value_first`, `P3_best_value`, and `P5_best_value_replan` produce identical schedules and identical losses** (all three tie).
- **By absolute data/value lost (the primary metric used here because mission downlink capacity is measured in total MB/value delivered):** The tied **`P2` / `P3` / `P5` group loses the most**, dropping from **`5702.11 MB`** (`6384.65` value) on `S1` to **`5266.96 MB`** (`5897.20` value) on `S4`—an absolute loss of **`435.15 MB`** (`487.45` value).
- **By relative percentage lost:** **`P1_count_first` loses the highest percentage (`8.11%`)**, dropping `402.30 MB` from `4963.09 MB` to `4560.79 MB`, compared to **`7.63%`** for the tied `P2` / `P3` / `P5` group (`435.15 / 5702.11`), because `P1`'s shorter average pass durations lose a larger fraction of each pass to the fixed `40 s` (`2e`) boundary clip.
- By comparison, `P4a_margin_15s` loses only **`112.41 MB`** (`2.03%`, from `5548.89` to `5436.48 MB`), and `P4b_margin_30s` loses **`0.00 MB`** (`0.00%`, remaining at `5211.66 MB`).

### 4.3 What did replanning cost in changed reservations (`P5_best_value_replan`)?
- Distinguishing **true plan changes (`real_reservations_changed`)** from raw cancel-all/re-book churn (`raw_cancellations_and_rebookings`) in `results_table.csv` (`F13`):
  - **`S2_outage`:** `P5` made **`43` real reservation changes** (`99` raw cancel/re-book events), eliminating all `16` mid-outage `FAILED` events (`0` failed vs. `16` in `P3`) while delivering `4090.76 MB` (`53` passes) vs. `P3`'s `4145.70 MB` (`54` passes, because `LEAD_TIME_RULE = 60 s` excluded `W054` starting `23 s` after `Svalbard` recovered at `57600 s`).
  - **`S3_urgent_request`:** `P5` made only **`4` real reservation changes** (`88` raw churn events) to swap conflicting passes in favor of `METEOR-M2 4` after `35400 s`, raising delivered value from **`7766.72`** (`P3`) to **`8091.59`** (**`+324.87` value**).
  - **`S5_combined`:** `P5` made **`43` real reservation changes** (`135` raw churn events), avoiding all `16` station-outage failures (`0` failed) while keeping polar fleet latency at `720.00 min`.

### 4.4 What margin was worth its lost time (`P4a_margin_15s` vs. `P4b_margin_30s`) — Mechanism & Unseen Error Tests (`F11`, `F12`)?
- **Corrected mechanism (`F11`):** `P4a_margin_15s` already schedules **`73` passes** on `S1_normal_day` (`e = 0 s`), where trimming `15 s` off each end sacrifices **`153.22 MB`** (`5548.89` vs. `5702.11 MB` for `P3`). When `e = 20 s` hits in `S4_prediction_error`, **`P4a_margin_15s` outperforms `P3` (`5436.48` vs. `5266.96 MB`, `+169.52 MB`) not because extra passes appear under `S4`, but because its pre-trimmed `15 s` buffer absorbs `15 s` of the `20 s` boundary error at each end**: `P3` absorbs `0 s` of error and loses **`435.15 MB`**, `P4a` absorbs `30 s` of the `40 s` total error per pass and loses only **`112.41 MB`**, and `P4b_margin_30s` absorbs the entire `40 s` error (`0.00 MB` lost between `S1` and `S4`).
- **Nuance on `15 s` vs. `20 s` and unseen scenarios (`S6_error_10s`, `S7_error_30s`):** Because a `15 s` margin does not fully cover a `20 s` error (leaving `5 s` per end unbuffered), `P4a` still loses `112.41 MB` on `S4`. Across the unseen test scenarios (`results_table.csv`), `P4a_margin_15s` wins on `S6_error_10s` (`5548.89 MB` vs. `P3`'s `5484.53 MB`, since `15 s >= 10 s` absorbs 100% of the `10 s` error) and ties `P4b_margin_30s` at the top of `S7_error_30s` (`5211.66 MB` vs. `P3`'s `5049.38 MB`), whereas `P4b_margin_30s` over-trims on `S1`, `S4`, and `S6` (`-490.45 MB` penalty on `S1`) and increases `S5` polar fleet latency to `850.00 min`.

---

## 5. Limitations

1. **Simplified constant rates, backlogs, and weights (`CONFIG` in `twin.py`):** Downlink rates (`0.50`–`2.00 Mbps`), pass backlog caps (`40`–`180 MB`), and priority multipliers (`0.8`–`1.2`) are deterministic exercise assumptions rather than adaptive coding/modulation link budgets.
2. **Synthetic uniform prediction errors (`scenarios/scenarios.json`):** Scenarios `S4` (`20.0 s`), `S5`/`S6` (`10.0 s`), and `S7` (`30.0 s`) apply identical symmetric boundary errors to every pass rather than stochastic TLE-age-dependent along-track timing residuals.
3. **Single 24-hour horizon & `ISS (ZARYA)` backlog capacity (`fleet-scheduling/windows.csv`):** With only `5` passes/day over the 3 stations, `ISS (ZARYA)` cannot clear a `200 MB` initial queue in 24 hours (`iss_latency_min = 1440.00` and `oldest_undelivered_age_min = 1440.00` in `results_table.csv`, omitted from the main table above in favor of `polar_fleet_latency_min`).
4. **Full-horizon cancellation on replan (`policies.py`):** When `P5_best_value_replan` triggers, it cancels all future `RESERVED` bookings before re-solving DP, even though `real_reservations_changed` shows only `4` to `43` bookings actually change (`raw_cancellations_and_rebookings` is retained in `results_table.csv`).
5. **Designed `S8` greedy-trap scenario vs. real `83` windows (`R4`):** `S8_greedy_trap_pattern` is a constructed test pattern built specifically so greedy selection fails against dynamic programming, making it a test of scheduler logic rather than a claim about real operating days; on the actual `83` windows (`S1`–`S7`), greedy value does not make a different choice from `P3_best_value`.
6. **Rounding once at the end (`R5`):** Numerical values are kept unrounded during simulation and rounded once at the end to `2` decimal places (`round(..., 2)`), so values near a half-cent boundary (such as `S8` / `P4b` around `957.67–957.68 MB`) can differ by `0.01 MB` across re-runs.

---

## 6. Connection to Continuous Handover at Mega-Constellation Scale (`starlink-case-study/STARLINK_CASE_STUDY.md`)

- In this session's small-fleet twin (`5` satellites, `3` stations, `83` windows/day from `fleet-scheduling/windows.csv`), a single steerable antenna per station creates discrete scheduling conflicts (`13` windows dropped in `S1_normal_day`), and replanning mid-day (`P5_best_value_replan`) alters `4` to `43` real reservations (`88` to `135` raw cancel/re-book events in `results_table.csv`).
- By contrast, our Session 29 measurements (`starlink-case-study/analysis_summary.json` and `hanoi_24h_counts.csv`) showed `10,590` Starlink satellites placing **`26` to `57` satellites simultaneously above `25.0 deg`** over Hanoi (`average 39.55`). At **`10 s` sampling** (`hanoi_1h_handovers_10s.csv`), the highest-elevation satellite changed **`118` times in `60` minutes** with a dwell range of **`10`–`70 s`** at `10 s` resolution (median **`30 s`**), and at **`5 s` sampling** (`hanoi_1h_handovers_5s.csv`) it changed **`120` times** with a dwell range of **`5`–`65 s`** at `5 s` resolution (median **`30 s`**). At that scale, pre-reserved discrete pass windows (`REQUESTED -> RESERVED`) and offline DP interval packing are replaced entirely by real-time, closed-loop phased-array beam steering and continuous handover.

---

## 7. Self-Check Answers (Section 7)

1. **Why is it important that the twin rejects an impossible plan with a reason, rather than quietly adjusting it?**
   - Quietly auto-fixing overlaps or lead-time violations hides scheduler bugs and gives false confidence that an invalid plan works. Rejecting impossible reservations with an explicit rule code (`OVERLAP_RULE`, `LEAD_TIME_RULE`, `INVALID_WINDOW_RULE`) exposes scheduling defects immediately during simulation before live antenna time is risked.
2. **Policy 3 is the best on a normal day. Why can it lose to a simpler policy once prediction error is added?**
   - `P3_best_value` reserves the full predicted `[AOS, LOS)` interval with zero safety buffer (`0 s` margin). When prediction error (`e = 20 s` in `S4_prediction_error`) shrinks every window by `40 s` total, `P3` absorbs the full `435.15 MB` loss across its `70` passes, whereas `P4a_margin_15s`—which already trimmed `15 s` from each end during planning—absorbs `30 s` of the `40 s` error per pass, losing only `112.41 MB` and finishing ahead (`5436.48 MB` vs. `5266.96 MB`).
3. **What does replanning cost that a static plan does not, and when is that cost worth paying?**
   - Replanning costs **schedule stability (reservation churn)**—creating `4` to `43` real reservation changes (`88` to `135` raw cancel/re-book log entries in `results_table.csv`), which requires re-uploading command schedules and risks losing passes inside the `60 s` lead-time window (`W054` at `Svalbard` in `S2_outage`). That cost is worth paying when a mid-day shock substantially alters mission priorities or asset availability—such as `S3_urgent_request`, where `4` real changes raised delivered value from `7766.72` to `8091.59` (`+324.87`).
4. **What would you need before you could trust a twin's results for a real network?**
   - You would need empirical calibration and validation against historical station logs: measured antenna slew/retune setup and teardown distributions, empirical `AOS`/`LOS` prediction error distributions as a function of TLE age and elevation, realistic RF link budgets (weather/rain fade, elevation-dependent throughput), and replay validation showing the twin reproduces past real-world pass outcomes within known error bounds.

---

## 8. Explain-It Answers (Review Section 7, Questions 2 & 3)

### Explain-It Q2: P4a delivered less than P3 on a normal day and more on S4. Which mechanism explains both, using the logs?
- Looking at `results/logs/S1_normal_day__P4a_margin_15s.json` and `results/logs/S4_prediction_error__P4a_margin_15s.json`, `P4a_margin_15s` submits reservations that are already shrunk by `15.0 s` at both start and end (`30.0 s` shorter per pass than the raw `windows.csv` interval). On `S1_normal_day` (`e = 0 s`), the actual satellite signal covers the full raw window, so `P4a`'s `15.0 s` buffers at each end sit idle (`usable_time_s = pred_dur - 30.0 s` in `S1_normal_day__P4a_margin_15s.json`), throwing away `153.22 MB` compared to `P3_best_value` (`5548.89` vs. `5702.11 MB`). On `S4_prediction_error` (`e = 20.0 s`), the real signal shrinks by `20.0 s` at each end (`40.0 s` total); because `P4a` was already sitting inside `[start_s + 15, end_s - 15)`, `15.0 s` of that `20.0 s` error at each end overlaps the idle safety buffer rather than active downlink time, so each `P4a` pass loses only an extra `10.0 s` (`112.41 MB` total loss across the day) while `P3` loses the full `40.0 s` per pass (`435.15 MB` total loss).

### Explain-It Q3: P2 and P3 gave identical results in every scenario. What would a scenario need so they differ, and why did yours not?
- Greedy-by-value (`P2_value_first`) only fails against Weighted Interval DP (`P3_best_value`) when a station's schedule contains a **triple-straddling conflict** (`W1 / W2 / W3`): a single high-value pass `W2` that overlaps two disjoint passes `W1` and `W3` on the same antenna, where `value(W2) > value(W1)` and `value(W2) > value(W3)` (so greedy picks `W2` first), but `value(W1) + value(W3) > value(W2)` (so DP picks both `W1` and `W3`). Our original `S1`–`S7` scenarios reused `fleet-scheduling/windows.csv`, which has **zero** such triple-straddling clusters on `Hanoi`, `Nairobi`, or `Svalbard`, so greedy and DP made identical choices on every antenna. When we added `S8_greedy_trap_pattern` (`scenarios/s8_greedy_trap_windows.csv`) containing `6` such `W1/W2/W3` clusters (`NOAA 20` straddling `METEOR-M2 3` and `METEOR-M2 4`), `P2_value_first` fell into the greedy trap (`10` passes, `844.50 MB`, `903.75` value) while `P3_best_value` selected the `12` outer passes (`16` total passes, `1084.50 MB`, `1257.75` value).
