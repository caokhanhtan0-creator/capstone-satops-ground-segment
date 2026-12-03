# Fleet Management & Multi-Station Scheduling Notes (Session 28)

All quantitative values in this document are extracted directly from the committed files in `fleet-scheduling/` (`fleet.tle`, `windows.csv`, `part_b_summary.json`, `test_output.txt`, `part_c_results.json`, and `part_d_results.json`).

---

## 1. What a Fleet Is and What Changes with Scale

- **Fleet vs. constellation, and homogeneous vs. heterogeneous:** A *fleet* is any collection of spacecraft operated by one organization, regardless of whether their orbits are coordinated. A *constellation* is a specialized fleet whose orbital planes and phasing are deliberately engineered together to provide joint coverage or revisit (such as navigation, broadband, or Earth-observation revisit). A *homogeneous* fleet shares identical spacecraft hardware, flight software, and operational limits, whereas a *heterogeneous* fleet mixes spacecraft designs, orbital inclinations, ages, and payload interfaces—requiring per-type procedures and higher engineering overhead.
- **Human attention does not scale:** One operator can manually inspect every pass of one satellite. Scaling to ten identical satellites requires automated pass execution and scheduling, and scaling to a hundred requires *exception-based operations*: software executes nominal contacts automatically while operators intervene only on flagged anomalies.
- **Health becomes a fleet distribution:** Instead of asking whether one satellite's bus voltage is in range, fleet operators evaluate how many spacecraft are out of range and whether failures cluster. A simultaneous anomaly across many spacecraft points to a common cause (a shared ground station chain, a fleet-wide telecommand, or a buggy flight software build), whereas a single-unit excursion points to spacecraft-specific hardware.
- **Commands have blast radius:** A malformed command sent to one spacecraft affects one asset; broadcast across a fleet, it can disable the entire mission. Operational teams therefore roll out configuration or software updates to one or two canary satellites first, verify telemetry, and only then expand.
- **Configuration tracking and the planning layer:** Each spacecraft's active software version, TLE epoch, and channel alarm thresholds must be tracked explicitly so anomaly diagnosis does not degrade into guesswork. Architecturally, fleet operations sit one layer above the single-satellite six-stage pipeline (Sessions 22–24): a fleet planning layer decides *which* satellite uses *which* antenna *when* before handing individual passes down to station capture/decode pipelines.

---

## 2. Scheduling Objectives, Three Methods, and Test Verification

### 2.1 Common Scheduling Objectives
Because multiple satellites compete for limited antenna time (with each antenna serving at most one satellite at a time over half-open intervals `[start, end)`), different operational objectives produce different schedules from the same candidate windows:
1. **Maximize pass count:** Serve as many non-overlapping passes as possible regardless of duration or payload volume.
2. **Maximize total value / throughput:** Deliver the highest weighted data volume (`downlink_rate x contact_time`, capped by onboard backlog and scaled by mission priority).
3. **Minimize data latency:** Keep the oldest undelivered data fresh by minimizing the longest contact gap per satellite.
4. **Fairness / anti-starvation:** Ensure lower-priority or lower-inclination spacecraft still receive regular contacts rather than being permanently preempted.

### 2.2 Three Single-Antenna Methods + Multi-Antenna Overlap Depth (`fleet-scheduling/scheduler.py`)
- **Strategy 1 — Earliest-Finish-First (`earliest_finish_first`):** Sorts candidate windows at each station by end time ascending and greedily selects every non-overlapping window. Provably maximizes the *count* of served passes on one antenna, but ignores window value and duration.
- **Strategy 2 — Greedy by Value (`greedy_by_value`):** Sorts candidate windows by descending value and accepts each window that does not conflict with already-selected windows. Fast, but suboptimal when one medium-value long window blocks two non-overlapping windows whose combined value is higher.
- **Strategy 3 — Weighted Interval Scheduling via Dynamic Programming (`weighted_interval_dp`):** Sorts windows by effective end time (`end_s + setup_teardown_s`), finds the rightmost non-conflicting predecessor `p[i]` via binary search, and solves `dp[i + 1] = max(dp[i], value[i] + dp[p[i] + 1])`. Guarantees the exact maximum total value per antenna.
- **Multi-Antenna Depth Check (`max_overlap_depth`):** Sweep-line event counter over half-open `[start_s, end_s + setup_teardown_s)` intervals returning the peak simultaneous overlap per station—the minimum number of antennas required to serve 100% of candidate windows without drops.

### 2.3 Benchmark Test Cases and Raw Pytest Output (`fleet-scheduling/test_output.txt`)
- **Case 1 (Unweighted, Section 3):** Windows `A [0, 10)`, `B [5, 15)`, `C [12, 20)`, `D [18, 25)` -> `earliest_finish_first` selects `2` windows (`['A', 'C']`) and `max_overlap_depth` returns `{'Hanoi': 2}`.
- **Case 2 (Weighted, Section 3):** Windows `W1 [0, 10)` (value `5`), `W2 [8, 18)` (value `9`), `W3 [12, 22)` (value `5`) -> `greedy_by_value` picks `['W2']` for total value `9.0`, whereas `weighted_interval_dp` picks `['W1', 'W3']` for optimal total value `10.0`.
- **Edge Cases:** Touching half-open intervals `[0, 10)` and `[10, 20)` do not conflict (`2` served, depth `1`); empty list `[]` returns `[]` / `{}`; three identical `[5, 15)` windows return `1` served and depth `3`.

Raw test execution output (`fleet-scheduling/test_output.txt` via `python3.11 -m pytest fleet-scheduling/test_scheduler.py -v`):
```text
============================= test session starts ==============================
platform linux -- Python 3.11.13, pytest-9.1.1, pluggy-1.6.0 -- /usr/bin/python3.11
cachedir: .pytest_cache
rootdir: <USER_HOME>/dev/satops-internship
plugins: anyio-4.15.1
collecting ... collected 6 items

fleet-scheduling/test_scheduler.py::test_case1_unweighted_earliest_finish_and_depth PASSED [ 16%]
fleet-scheduling/test_scheduler.py::test_case2_weighted_greedy_vs_dp PASSED [ 33%]
fleet-scheduling/test_scheduler.py::test_half_open_touching_intervals_do_not_conflict PASSED [ 50%]
fleet-scheduling/test_scheduler.py::test_empty_window_list PASSED        [ 66%]
fleet-scheduling/test_scheduler.py::test_identical_windows_same_station PASSED [ 83%]
fleet-scheduling/test_scheduler.py::test_multi_station_independence_and_real_windows_csv PASSED [100%]

============================== 6 passed in 0.02s ===============================
```

### 2.4 Strategy Comparison on Real Predicted Windows (`fleet-scheduling/part_c_results.json`)
| Strategy (`1` antenna / station) | Candidate Windows (`windows.csv`) | Served | Dropped | Total Contact Min | Assumed Data (MB) | Total Value |
|---|---|---|---|---|---|---|
| Earliest-Finish-First (`earliest_finish`) | `83` | `70` | `13` | `585.48` | `4963.09` | `5636.694` |
| Greedy by Value (`greedy_value`) | `83` | `70` | `13` | `607.3` | `5702.11` | `6384.649` |
| Weighted Interval DP (`weighted_dp`) | `83` | `70` | `13` | `607.3` | `5702.11` | `6384.649` |

- **Per-station peak overlap depth (`part_c_results.json`):** `Hanoi = 2`, `Nairobi = 2`, `Svalbard = 2` (so 2 antennas per station would serve all `83` windows with `0` drops; with `1` antenna per station, `13` windows are dropped: `2` at `Hanoi`, `1` at `Nairobi`, `10` at `Svalbard`).
- **Note on Greedy vs. DP on `windows.csv` (Verified Triple-Straddling Count):** Counting per station the number of candidate windows that overlap two other mutually non-overlapping windows (`W1 / W2 / W3` triple-straddling structures in `windows.csv`) yields **`Hanoi = 0` (out of `17`)**, **`Nairobi = 0` (out of `14`)**, and **`Svalbard = 0` (out of `52`)** (`0` across all `83` windows). Because no window bridges two disjoint windows on any single antenna in this 24-hour snapshot, `greedy_value` and `weighted_dp` make identical selections and both achieve `6384.649` (`70` served, `607.3` contact minutes in `part_c_results.json`); `test_case2_weighted_greedy_vs_dp` in `test_output.txt` (and Session 30 Scenario `S8_greedy_trap_pattern`) proves DP strictly beats Greedy when triple-straddling intervals exist.

---

## 3. Part B Window Summary & Part D Network Experiment Results

### 3.1 Fixed Fleet & Ground Network Parameters (`fleet-scheduling/fleet.tle`, `fleet-scheduling/part_b_summary.json`)
- **Evaluation Horizon (UTC):** `2026-11-25T00:00:00Z` to `2026-11-26T00:00:00Z` (`1440.0` minutes; `part_b_summary.json`).
- **Elevation Mask & Boundary Rule:** `10.0 deg` minimum elevation; keep all passes with `AOS` in `[2026-11-25T00:00:00Z, 2026-11-26T00:00:00Z)` and allow `LOS` up to `+30 min` past `2026-11-26T00:00:00Z` (`part_b_summary.json`).
- **Ground Stations (`predict_windows.py`):** `Hanoi` (`21.0285 N, 105.8542 E, 20.0 m`), `Nairobi` (`-1.2921 N, 36.8219 E, 1795.0 m`), `Svalbard` (`78.2232 N, 15.6267 E, 450.0 m`).
- **Saved TLE Epochs & Orbital Periods (`fleet-scheduling/fleet.tle`):**
  - `METEOR-M2 3` (NORAD `57166`): epoch `2026-11-24T22:56:38Z`, inclination `98.5892 deg`, `14.24056784 rev/day` (period `101.12 min`).
  - `METEOR-M2 4` (NORAD `59051`): epoch `2026-11-25T00:07:45Z`, inclination `98.7252 deg`, `14.22443875 rev/day` (period `101.23 min`).
  - `NOAA 19` (NORAD `33591`, **listed in the catalogue, not transmitting — decommissioned in 2025, kept as a test object**): epoch `2026-11-25T02:27:25Z`, inclination `99.0138 deg`, `14.13224557 rev/day` (period `101.89 min`).
  - `NOAA 20 (JPSS-1)` (NORAD `43013`): epoch `2026-11-25T03:07:53Z`, inclination `98.7556 deg`, `14.19563869 rev/day` (period `101.44 min`).
  - `ISS (ZARYA)` (NORAD `25544`): epoch `2026-11-25T04:17:04Z`, inclination `51.6327 deg`, `15.48926227 rev/day` (period `92.97 min`).

### 3.2 Part B Contact Window Summary (`fleet-scheduling/part_b_summary.json` & `fleet-scheduling/windows.csv`)
| Satellite | Hanoi Passes | Nairobi Passes | Svalbard Passes | Total Passes | Total Contact Min (All 3 Stations) | Longest Gap with All 3 Stations (Min) |
|---|---|---|---|---|---|---|
| `METEOR-M2 3` | `2` | `3` | `14` | `19` | `158.64` | `116.07` |
| `METEOR-M2 4` | `4` | `3` | `13` | `20` | `175.55` | `117.7` |
| `NOAA 19` | `4` | `3` | `12` | `19` | `177.42` | `116.8` |
| `NOAA 20 (JPSS-1)` | `4` | `3` | `13` | `20` | `173.65` | `119.05` |
| `ISS (ZARYA)` | `3` | `2` | `0` | `5` | `28.82` | `310.82` |
| **Fleet Total (`windows.csv`)** | **`17`** | **`14`** | **`52`** | **`83`** | **`714.08`** | — |

#### Part B Sanity Checks (`windows.csv`, `fleet.tle`, `satops-pipeline/plan.py`)
- **Orbital periods & pass durations:** All 5 LEO satellites have periods between `92.97 min` and `101.89 min` (`14.13` to `15.49 rev/day` from `fleet.tle`). Across all `83` windows in `windows.csv`, pass durations above `10.0 deg` range from `1.1 min` (grazing `10.14 deg` pass) to `11.17 min` (overhead `89.53 deg` pass), with median `9.62 min`.
- **Polar vs. inclined orbit geometry at Svalbard:** The four Sun-synchronous polar satellites (`98.59 deg` to `99.01 deg` inclination) get `12` to `14` passes/day at `Svalbard` (`78.2232 N`), whereas `ISS (ZARYA)` (`51.6327 deg` inclination) has **`0` passes** at `Svalbard` because its ground track never reaches `78.22 N` (`part_b_summary.json`).
- **Cross-check against Session 22 `satops-pipeline/plan.py` (Matched by Satellite & AOS):** Matching the `METEOR-M2 3` pass at `Hanoi` on `2026-11-25` by satellite and `AOS` window, `windows.csv` (`10.0 deg` mask) records `start_utc = 2026-11-25T02:18:10Z`, `end_utc = 2026-11-25T02:28:45Z`, `max_el_deg = 75.17`; Session 22 `predict_passes()` (`0.0 deg` horizon mask on the same TLE) finds the matching pass at `aos_utc = 2026-11-25T02:15:50Z`, `los_utc = 2026-11-25T02:31:04Z`, `max_elevation_deg = 75.17` (the `0 deg` horizon window starts `140 s` earlier and ends `139 s` later than the `10 deg` mask window, with `0.00 deg` peak elevation difference).

### 3.3 Part D Ground Network Scaling & Simulated Outage (`fleet-scheduling/part_d_results.json`)
All runs below use `weighted_dp` (`1` antenna per active station, `1440.0 min` horizon):

| Scenario (`part_d_results.json`) | Active Stations | Served / Candidate | Dropped | Contact Min Used | Assumed Data (MB) | Busiest Station (Utilisation) | Longest Gap per Satellite (Min) |
|---|---|---|---|---|---|---|---|
| 1 Station (`Hanoi`) | `Hanoi` | `15 / 17` | `2` | `122.21` | `1087.63` | `Hanoi` (`8.49%`) | METEOR-M2 3: `659.52`, METEOR-M2 4: `639.27`, NOAA 19: `566.73`, NOAA 20 (JPSS-1): `641.37`, ISS (ZARYA): `791.23` |
| 2 Stations (`Hanoi + Nairobi`) | `Hanoi, Nairobi` | `28 / 31` | `3` | `234.98` | `2109.03` | `Hanoi` (`8.49%`) | METEOR-M2 3: `351.87`, METEOR-M2 4: `450.98`, NOAA 19: `354.02`, NOAA 20 (JPSS-1): `343.62`, ISS (ZARYA): `791.23` |
| 3 Stations (`Hanoi + Nairobi + Svalbard`) | `Hanoi, Nairobi, Svalbard` | `70 / 83` | `13` | `607.3` | `5702.11` | `Svalbard` (`25.86%`) | METEOR-M2 3: `201.5`, METEOR-M2 4: `450.98`, NOAA 19: `116.8`, NOAA 20 (JPSS-1): `178.25`, ISS (ZARYA): `791.23` |
| Simulated Outage: `Svalbard` Lost (Replan on `Hanoi + Nairobi`) | `Hanoi, Nairobi` | `28 / 31` | `3` | `234.98` | `2109.03` | `Hanoi` (`8.49%`) | METEOR-M2 3: `351.87`, METEOR-M2 4: `450.98`, NOAA 19: `354.02`, NOAA 20 (JPSS-1): `343.62`, ISS (ZARYA): `791.23` |
| Simulated Outage: `Hanoi` Lost (Replan on `Nairobi + Svalbard`) | `Nairobi, Svalbard` | `55 / 66` | `11` | `485.09` | `4614.48` | `Svalbard` (`25.86%`) | METEOR-M2 3: `204.28`, METEOR-M2 4: `649.72`, NOAA 19: `305.32`, NOAA 20 (JPSS-1): `405.0`, ISS (ZARYA): `1170.55` |

#### Part D Network Trade-Off Analysis (`part_d_results.json`)
Adding `Nairobi` as a second mid/low-latitude station roughly doubles total scheduled contact time from `122.21 min` (`15` windows) to `234.98 min` (`28` windows) and cuts the longest gap for all four polar satellites by `30%` to `46%` (for example, `METEOR-M2 3` drops from `659.52 min` to `351.87 min`). Adding `Svalbard` as the third station provides the largest jump in total capacity—pushing served windows to `70`, contact minutes to `607.30 min`, and assumed data volume to `5702.11 MB`—while reducing `NOAA 19` and `NOAA 20 (JPSS-1)` longest gaps to `116.80 min` and `178.25 min`. However, `Svalbard` completely stops helping `ISS (ZARYA)` (whose longest gap stays pinned at `791.23 min` across 1, 2, and 3 stations due to its `51.6327 deg` inclination), and `Svalbard` still leaves `METEOR-M2 4` at a `450.98 min` gap because `10` overlapping polar passes at `Svalbard` must be dropped with only one antenna (`25.86%` utilisation). Simulating a `Svalbard` outage (`outage_svalbard_lost_replan`, leaving only `Hanoi + Nairobi`) costs `372.32 min` of contact (`607.30` down to `234.98 min`), drops assumed throughput by `63.0%` (`5702.11` to `2109.03 MB`), and more than triples `NOAA 19`'s longest gap from `116.80 min` to **`354.02 min`**, whereas losing `Hanoi` (`outage_hanoi_lost_replan`, leaving `Nairobi + Svalbard`) retains `485.09 min` of polar contact, increases `NOAA 19`'s longest gap to **`305.32 min`**, and inflates `ISS (ZARYA)`'s longest gap from `791.23 min` to `1170.55 min`.

---

## 4. Explicit Assumptions List (`fleet-scheduling/scheduler.py` & `predict_windows.py`)

Every value below is an explicit simplified engineering assumption defined in `CONFIG` (`fleet-scheduling/scheduler.py`) and constants (`fleet-scheduling/predict_windows.py`), not measured spacecraft telemetry:
- **Antenna count (`CONFIG['antennas_per_station'] = 1`):** Each station operates exactly `1` steerable antenna capable of tracking one satellite at a time across all bands.
- **Setup and teardown time (`CONFIG['setup_teardown_s'] = 0.0`):** Zero slewing/retuning guard time between passes (half-open `[start_s, end_s)` intervals).
- **Downlink rates (`CONFIG['downlink_rate_mbps']`):** Assumed constant payload rates of `1.20 Mbps` (`METEOR-M2 3`, `METEOR-M2 4`), `0.67 Mbps` (`NOAA 19`), `2.00 Mbps` (`NOAA 20 (JPSS-1)`), and `0.50 Mbps` (`ISS (ZARYA)`).
- **Per-pass onboard backlog caps (`CONFIG['max_pass_backlog_mb']`):** Assumed maximum deliverable data per pass of `120.0 MB` (`METEOR-M2 3`, `METEOR-M2 4`), `80.0 MB` (`NOAA 19`), `180.0 MB` (`NOAA 20 (JPSS-1)`), and `40.0 MB` (`ISS (ZARYA)`).
- **Mission priority weights (`CONFIG['priority_weight']`):** Assumed multipliers of `1.2` (`METEOR-M2 3`, `METEOR-M2 4`), `1.1` (`NOAA 20 (JPSS-1)`), `1.0` (`NOAA 19`), and `0.8` (`ISS (ZARYA)`).
- **Elevation mask (`ELEVATION_MASK_DEG = 10.0`):** Passes below `10.0 deg` elevation are excluded.

---

## 5. Limitations

1. **Static TLE snapshot / TLE age (`fleet.tle`):** All `83` windows in `windows.csv` are SGP4 predictions propagated from a single frozen TLE file (`fleet.tle`, epochs `2026-11-24T22:56:38Z` to `2026-11-25T04:17:04Z`), not live recordings. Over a 24-hour horizon, atmospheric drag and unmodeled maneuvers shift actual AOS/LOS by seconds and require periodic replanning.
2. **Simplified static value model (`scheduler.py`):** Window values are computed independently per pass (`min(duration * rate / 8, backlog_cap) * weight`) without stateful onboard buffer accumulation across consecutive orbits; serving a pass at `Svalbard` does not reduce the backlog waiting 50 minutes later at `Hanoi`.
3. **Fixed 24-hour horizon (`part_b_summary.json`):** Evaluating a hard `1440.0 min` boundary (`2026-11-25T00:00:00Z` to `2026-11-26T00:00:00Z`) measures initial/trailing edge gaps from `00:00Z` and `24:00Z` rather than a continuous multi-day steady state.
4. **Zero setup/teardown and band compatibility (`CONFIG['setup_teardown_s'] = 0.0`):** Real ground stations need antenna slew/retune time between passes and have hardware band restrictions (VHF/L-band vs. S/X-band); our `1`-antenna model assumes universal band agility and instant handoff.
5. **Decommissioned `NOAA 19` retained as a catalog test object (`fleet.tle`):** `NOAA 19` (NORAD `33591`) was decommissioned in 2025 (Session 23 notes) and is no longer an active transmitting payload satellite; it remains in `fleet.tle` because public TLE catalogs still track the object, and we explicitly label and keep it here solely as a non-transmitting orbital test object so our `83`-window geometry benchmark remains reproducible.

---

## 6. What to Compare in Session 30

- **Owned fixed network vs. commercial Ground-Station-as-a-Service (GSaaS):** Compare our fixed 3-station owned network (`Hanoi`, `Nairobi`, `Svalbard`, `70` served passes, `607.30 min` in `part_c_results.json`) against pay-per-minute / pay-per-pass commercial GSaaS pricing models.
- **Cost-aware objective function:** Add per-pass or per-minute station rental cost to `weighted_interval_dp` so the scheduler optimizes net mission value (`value - station_cost`) rather than raw data value alone.
- **Stateful onboard storage & setup-time sensitivity:** Compare static per-pass value against stateful buffer tracking and non-zero antenna turnaround times (`setup_teardown_s > 0`), and measure how much additional capacity a second antenna at `Svalbard` (`max_overlap_depth = 2`, recovering the `10` dropped polar passes in `part_c_results.json`) buys versus renting commercial passes.

---

## 7. Self-Check Answers (Section 7)

1. **Why can a fault that appears on several satellites at once point to a different cause than a fault on one?**
   - Independent hardware failures rarely occur simultaneously across multiple spacecraft. A correlated anomaly across several satellites points to a shared dependency—such as a common ground station receiver/decoder chain, a fleet-wide telecommand upload, a shared flight-software release, or a space-weather event—whereas a single-satellite fault isolates the issue to that spacecraft's onboard hardware or local state.
2. **Why is the longest gap between contacts, not the average, the number that decides data latency?**
   - Worst-case delivery delay is bounded by the longest blackout interval during which telemetry or payload data sits onboard waiting for the next downlink opportunity. Even if frequent high-latitude passes keep the *average* gap small, one long orbit-geometry gap (such as `791.23 min` for `ISS (ZARYA)` or `450.98 min` for `METEOR-M2 4` in `part_d_results.json`) sets the maximum age of data reaching operators.
3. **With one antenna, what does earliest-finish-first maximise, and why does greedy-by-value fail on test case 2?**
   - `earliest_finish_first` maximizes the *total number (count) of non-overlapping passes* served by leaving the antenna free as early as possible after each contact. In Case 2 (`W1 [0, 10)` val `5`, `W2 [8, 18)` val `9`, `W3 [12, 22)` val `5`), `greedy_by_value` commits to `W2` (`9`) because it has the highest single value, which overlaps and blocks both `W1` and `W3` whose combined value is `5 + 5 = 10`.
4. **Your third station helped less than your second. What is the general reason, and when would a fourth station still be worth it?**
   - **The question's premise of diminishing returns at the third station does not hold in our dataset (`part_d_results.json`):** scheduled contact time rose from `122.21 min` with 1 station (`Hanoi`) to `234.98 min` with 2 stations (`+112.77 min` added by `Nairobi`) and then jumped to **`607.30 min`** with 3 stations (**`+372.32 min` added by `Svalbard`**), so `Svalbard` delivered more than triple the gain of `Nairobi`. This happens because four of our five spacecraft are high-inclination Sun-synchronous polar satellites (`98.59 deg` to `99.01 deg`) that pass within sight of high-latitude `Svalbard` (`78.2232 N`) on nearly every orbit (`12` to `14` passes/day each in `part_b_summary.json`, vs. only `2` to `4` passes/day each at `Hanoi` or `Nairobi`), even though `Svalbard` adds `0` passes for mid-inclination `ISS (ZARYA)` (`51.6327 deg`). Diminishing returns would instead appear when adding a **fourth station**—such as a second Arctic site (e.g., Tromso or Fairbanks) whose coverage footprint heavily overlaps `Svalbard` on the same polar revolutions, or another mid-latitude site where `ISS (ZARYA)` only offers `5` passes/day total—unless that fourth site is chosen specifically to close a longitudinal latency gap or provide outage redundancy.
