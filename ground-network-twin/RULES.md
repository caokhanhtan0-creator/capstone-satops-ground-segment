# Ground Network Digital Twin — Rules & Specification (Session 30, Part A)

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
