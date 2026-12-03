# Capstone Telemetry Analysis and Anomaly Detection Component (`TELEMETRY_COMPONENT.md`)

All telemetry data in this component is **simulated** with simplified physics (`capstone/telemetry/generate_simulated_telemetry.py`, `capstone/telemetry/DATA_CONTRACT.md`). All nominal ranges, cadences, and thresholds are **`placeholder`** values unless backed by a mission document.

> Instructor r1 update: sections "What it detects", "Method", the results tables, "False alarms", "Limitations" and "Old test results" were rewritten so every number matches a committed CSV or raw output. What changed and why is in `INSTRUCTOR_R1_NOTES.md`. The "Explanations & Self-Check" answers are the student's and were left as written.

## Purpose

This component adapts telemetry limit checking and anomaly detection for the 500 km circular SSO CubeSat mission scope (`capstone/CAPSTONE_SCOPE.md`), reusing existing repository tooling (`telemetry-dashboard/`, `health-monitoring/`, `anomaly-scenario/`, `anomaly-assistant/`) while keeping changes scoped to configuration and a dedicated telemetry component (`capstone/telemetry/`).

## Data contract summary

Defined in `capstone/telemetry/DATA_CONTRACT.md` (`60 s` step `placeholder`, UTC ISO 8601 `YYYY-MM-DDTHH:MM:SSZ` timestamps, `simulated` provenance):
- Channels: `timestamp_utc`, `batt_v` (`V`), `bus_current_a` (`A`), `panel_temp_c` (`degC`), `bus_temp_c` (`degC`), `attitude_rate_dps` (`deg/s`), `mode` (`NOMINAL`, `STANDBY`, `SAFE`), `reset_count` (`count`), `uptime_s` (`s`), `crc_ok` (`0`/`1`), and `rssi_dbm` (`dBm`).
- Missing value convention: empty strings or `NaN` on numeric channels; `UNKNOWN` or empty string on `mode`; `0` or `NaN` on `crc_ok`.
- Limits and thresholds are stored in `capstone/telemetry/limits.json` (`placeholder`) and `capstone/telemetry/thresholds.json` (`placeholder`).

## What it detects and what it does not

- **Detected rules (`capstone/telemetry/detector.py`, `capstone/telemetry/thresholds.json`):**
  - Range persistence (`range_persistence_steps=2`) against `capstone/telemetry/limits.json`.
  - `corrupted_frame_burst` (`ground_chain`) and `ground_link_crc_drop` (`ground_chain`).
  - `slow_drift:bus_temp_c` (`spacecraft`): `bus_temp_c` at least `1.0 degC` above the normal value for the same orbit phase (`capstone/telemetry/orbit_baseline.json`, built from normal-only seeds `21`-`28` by `build_orbit_baseline.py`) for `3` rows in a row. The earlier "6 steps rising" window rule was removed because the normal orbit warm-up satisfies it (see `CHANGE_LOG.md`, Change 4).
  - `flatline:panel_temp_c`, `counter_stall:uptime_s`, `reset_count_increment`, and `safe_mode_entered` (`spacecraft`).
- **What is not explicitly targeted or left for future work:**
  - Deep multi-channel correlation or complex orbital attitude dynamics beyond simplified simulation.
  - Drift on any channel other than `bus_temp_c`, and any drift smaller than about `1 degC` above the orbit curve.
  - Real flight telemetry (none exists for the capstone mission; only simulated data is evaluated).

## Method

1. Wrote `capstone/telemetry/DATA_CONTRACT.md` and `capstone/telemetry/TEST_PLAN.md` before changing detection rules.
2. `capstone/telemetry/generate_simulated_telemetry.py` is deterministic per seed. `capstone/telemetry/make_data.py` records the exact case list (including the explicit `--fault-family`/`--onset-step` for dev seeds `104`-`107`) and rewrites `sim_data/` byte for byte (checked by a unit test). Answer keys go to `/tmp/capstone_telemetry_keys/`, outside the repository.
3. Ran the `basic` control (plain range check only, `dev_control_basic.csv`) and the `extended` detector (`dev_results.csv`) on normal (`11`) and dev seeds (`101`-`107`).
4. Committed the detector, thresholds, baseline, generator and scoring, tagged `ss32-freeze-r1`, and only then generated and ran the instructor hold-out seeds `301`-`312` once (`holdout_r1_results.csv`, raw output in `holdout_r1_raw.txt`).

## Results on development seeds

Evaluated on **simulated** runs: `dev_results.csv` (extended) against `dev_control_basic.csv` (range only). Raw output: `dev_eval_raw.txt`, `dev_control_raw.txt`. A benign decoy run counts every flag as a false alarm and is never "detected".

| Case | Family | Onset (UTC) | Extended: first flag / latency / first reason / triggered by | Basic (range only) | False alarms (extended) |
|---|---|---|---|---|---:|
| `normal_11` | none | - | no flag | no flag | 0 |
| `dev_101` | `slow_drift` | `01:49:00Z` | `01:54:00Z` / `300 s` / `slow_drift:bus_temp_c` / extended rule | `4260 s` (`out_of_range:bus_temp_c`) | 0 |
| `dev_102` | `benign_mode_change` | `02:31:00Z` | no flag (decoy) | no flag | 0 |
| `dev_103` | `flatline_or_counter_stall` | `02:56:00Z` | `02:59:00Z` / `180 s` / `counter_stall:uptime_s` / extended rule | missed | 0 |
| `dev_104` | `corrupted_frame_burst` | `01:20:00Z` | `01:21:00Z` / `60 s` / `ground_link_crc_drop` / extended rule | missed | 0 |
| `dev_105` | `ground_link_crc_drop` | `01:30:00Z` | `01:31:00Z` / `60 s` / `out_of_range:rssi_dbm` / range check | `60 s` | 0 |
| `dev_106` | `battery_voltage_sag` | `01:40:00Z` | `01:41:00Z` / `60 s` / `out_of_range:batt_v` / range check | `60 s` | 0 |
| `dev_107` | `benign_mode_change` | `01:50:00Z` | no flag (decoy) | no flag | 0 |

(All times `2026-11-27`.) The extended rules are what find the drift early (`300 s` vs `4260 s`), the counter stall and the corrupted burst (both missed by range checks). Ground-link and battery faults are found by plain range checks in both modes.

## Results on hold-out seeds

- Seeds `201`-`203` and `204`-`209` are **spent**: they were run against earlier detector versions. The `204`-`209` run was made with code that is not in the commit tagged `ss32-freeze-v2`, and its results (`2`, `7`, `1`, `10`, `10`, `1` pre-onset flags) came from the removed drift rule. They are not evidence for the current detector.
- Instructor hold-out `301`-`312` (two seeds per family, `make_data.py --balanced 301 312`), run once on tag `ss32-freeze-r1` (`holdout_r1_results.csv`, `holdout_r1_raw.txt`):

| Case | Family | Latency (s) | First reason | Triggered by | False alarms |
|---|---|---:|---|---|---:|
| `holdout_301` | `ground_link_crc_drop` | 60 | `out_of_range:rssi_dbm` | range check | 0 |
| `holdout_302` | `benign_mode_change` | decoy | no flag | - | 0 |
| `holdout_303` | `corrupted_frame_burst` | 60 | `ground_link_crc_drop` | extended rule | 0 |
| `holdout_304` | `battery_voltage_sag` | 60 | `out_of_range:batt_v` | range check | 0 |
| `holdout_305` | `slow_drift` | 360 | `slow_drift:bus_temp_c` | extended rule | 0 |
| `holdout_306` | `flatline_or_counter_stall` | 180 | `counter_stall:uptime_s` | extended rule | 0 |
| `holdout_307` | `ground_link_crc_drop` | 60 | `out_of_range:rssi_dbm` | range check | 0 |
| `holdout_308` | `benign_mode_change` | decoy | no flag | - | 0 |
| `holdout_309` | `corrupted_frame_burst` | 60 | `ground_link_crc_drop` | extended rule | 0 |
| `holdout_310` | `battery_voltage_sag` | 60 | `out_of_range:batt_v` | range check | 0 |
| `holdout_311` | `slow_drift` | 360 | `slow_drift:bus_temp_c` | extended rule | 0 |
| `holdout_312` | `flatline_or_counter_stall` | 180 | `counter_stall:uptime_s` | extended rule | 0 |

Result: `10` of `10` injected faults detected within `900 s`, `0` missed, both decoys quiet, `0` false alarms. The `basic` control on the same data (`holdout_r1_control_basic.csv`) misses `4` faults (`303`, `306`, `309`, `312`) and detects both drifts only after `4320 s` and `4020 s`.
- Student hold-out `401`-`412` (two seeds per family, `make_data.py --balanced 401 412 --prefix holdout --out-dir capstone/telemetry/holdout_r2_data`), run once after tagging `ss32-freeze-r2` at commit `43fd8be` (`holdout_r2_results.csv`, `holdout_r2_raw.txt`):

| Case | Family | Domain | Onset (UTC) | First Flag (UTC) | Latency (s) | First Reason | Triggered By | False Alarms |
|---|---|---|---|---|---:|---|---|---:|
| `holdout_401` | `ground_link_crc_drop` | `ground_chain` | `03:07:00Z` | `03:08:00Z` | 60 | `out_of_range:rssi_dbm` | range check | 0 |
| `holdout_402` | `benign_mode_change` | `none` | `03:05:00Z` | - | decoy | no flag | - | 0 |
| `holdout_403` | `corrupted_frame_burst` | `ground_chain` | `02:03:00Z` | `02:04:00Z` | 60 | `ground_link_crc_drop` | extended rule | 0 |
| `holdout_404` | `battery_voltage_sag` | `spacecraft` | `01:22:00Z` | `01:23:00Z` | 60 | `out_of_range:batt_v` | range check | 0 |
| `holdout_405` | `slow_drift` | `spacecraft` | `01:11:00Z` | `01:17:00Z` | 360 | `slow_drift:bus_temp_c` | extended rule | 0 |
| `holdout_406` | `flatline_or_counter_stall` | `spacecraft` | `02:47:00Z` | `02:50:00Z` | 180 | `counter_stall:uptime_s` | extended rule | 0 |
| `holdout_407` | `ground_link_crc_drop` | `ground_chain` | `01:26:00Z` | `01:27:00Z` | 60 | `out_of_range:rssi_dbm` | range check | 0 |
| `holdout_408` | `benign_mode_change` | `none` | `02:52:00Z` | - | decoy | no flag | - | 0 |
| `holdout_409` | `corrupted_frame_burst` | `ground_chain` | `03:02:00Z` | `03:03:00Z` | 60 | `ground_link_crc_drop` | extended rule | 0 |
| `holdout_410` | `battery_voltage_sag` | `spacecraft` | `01:37:00Z` | `01:38:00Z` | 60 | `out_of_range:batt_v` | range check | 0 |
| `holdout_411` | `slow_drift` | `spacecraft` | `01:55:00Z` | `02:00:00Z` | 300 | `slow_drift:bus_temp_c` | extended rule | 0 |
| `holdout_412` | `flatline_or_counter_stall` | `spacecraft` | `02:13:00Z` | `02:16:00Z` | 180 | `counter_stall:uptime_s` | extended rule | 0 |

Result: `10` of `10` injected faults detected within `900 s`, `0` missed, both decoys (`holdout_402`, `holdout_408`) quiet, `0` false alarms across all `12` runs (`REQ-A1/REQ-A2: PASS`). The `basic` control on the same data (`holdout_r2_control_basic.csv`, `holdout_r2_control_raw.txt`) misses `4` faults (`holdout_403`, `holdout_406`, `holdout_409`, `holdout_412`) and detects both drifts only after `2940 s` and `4260 s`.

## False alarms

- `normal_11` (seed `11`, not used for building the baseline): `0` flags (`dev_results.csv`).
- Pre-onset windows: `0` flags in every dev (`101`-`107`), instructor hold-out (`301`-`312`), and student hold-out (`401`-`412`) run; all six decoy runs (`dev_102`, `dev_107`, `holdout_302`, `holdout_308`, `holdout_402`, `holdout_408`) `0` flags.
- Before Change 4 the same fixture gave `13` flags on `normal_11` and `1`-`10` pre-onset flags per run; the cause is in `INSTRUCTOR_R1_NOTES.md`.

## Limitations

- All telemetry runs are **simulated** with simplified physics (`capstone/telemetry/generate_simulated_telemetry.py`); there is no real flight telemetry for this mission.
- The detector and the generator were written by the same person with the same orbit model. The baseline phase is anchored to the generator epoch (`orbit_baseline.json`, `epoch_utc`), so a perfect score here shows the rules are consistent with the simulation, not that they would work on a real satellite. A real mission would take the orbit phase from orbit propagation and the baseline from real nominal telemetry.
- All limits and thresholds in `capstone/telemetry/limits.json`, `telemetry-dashboard/limits.json`, and `capstone/telemetry/thresholds.json` are **`placeholder`** values; `drift_residual_degc = 1.0` is about four times the baseline residual scatter (`orbit_baseline.json`, `residual_sd_degc`).
- Runs are `240` steps (`4` hours), not `24` hours; false-alarm counts are per `4` hours.
- `battery_voltage_sag` drops below `11.40 V` at onset, so plain range persistence triggers on the second step.
- Only `bus_temp_c` has a drift rule.

## Old test results

- Baseline before changes: `93 passed, 1 warning in 6.03s` (`capstone/telemetry/BASELINE_TESTS.txt`).
- Clean clone run of the full test suite on merged branch `ss32` (`capstone/telemetry/OLD_TESTS_CLEAN_CLONE.txt`): `171 passed, 1 warning in 46.10s`, produced by:
  `git clone --branch ss32 . /tmp/satops_ss32_r2_clean && cd /tmp/satops_ss32_r2_clean && env -u ANTHROPIC_API_KEY python3.11 -m pytest -v`

## Open items

- **Retained as `placeholder` for `capstone-v1.0`:** Mission-specific flight/link parameters are out of scope; current limits and thresholds remain explicitly labelled `placeholder` (`LIMITATIONS.md`).
- **Resolved in Session 33 (`85c4208`):** Fixed both `anomaly-assistant/validate.py` false rejects (masking ISO-8601 timestamps before line-number extraction and narrowing `issue` verb matching in `next_checks`), verified by `test_repro_false_reject_1_iso_year_after_word_line` and `test_repro_false_reject_2_readonly_file_review_with_noun_issue`.

## Explanations & Self-Check

1. **Why a one-line radius mistake did not show up against raw output, and what check catches it:** Auditing a document against its own `raw_output.txt` only checks transcription fidelity, not whether the script formula is physically right. Comparing against an independent formula using equatorial radius (`6378.137 km + 500 km = 6878.137 km`) and the `500 km` sanity period (`94.62 min`, `15.22 rev/day`) catches the mismatch immediately.
2. **What caused the first flag on `dev_seed101` earlier and how it was confirmed:** In the earlier run, `bus_temp_c` (`20 + 0.35 * dt`) crossed the `40.0 degC` limit after `58` minutes (`3480 s`), producing `out_of_range:bus_temp_c` even in `basic` (range-only) mode, whereas the earlier `3.5 degC` drift condition did not trigger first. Running `basic` control confirmed the range check—not the drift rule—caused that flag.
3. **Why `holdout_201`–`203` did not prove the new ground-link rule, and what does:** Those runs were evaluated on plain range limits where `out_of_range:rssi_dbm` (`< -105.0 dBm`) and `out_of_range:batt_v` (`< 11.40 V`) fired first, and `201`–`203` did not cover all families evenly. Testing dedicated `ground_link_crc_drop` / `corrupted_frame_burst` cases, comparing `basic` vs. `extended` triggers, and evaluating fresh hold-out seeds (`204`–`209`) after a freeze tag properly tests the rules.
4. **What to do with `201`–`203` after changing the drift rule:** Mark `201`–`203` as spent/used prior to the update, do not treat them as fresh blind hold-out runs for the updated detector, and use a new hold-out set (`204`–`209`) run once after a new freeze tag (`ss32-freeze-v2`).
   - *Instructor note:* `ss32-freeze-v2` points at the old detector, so it did not freeze what produced the `204`-`209` results; the correct answer is the order commit code, tag, then generate and run the new set (see `INSTRUCTOR_R1_NOTES.md`).

## Explanations & Self-Check (Round 2)

1. **Largest 5-step normal gain on `bus_temp_c` and why the `1.6 degC` rising-window rule fired on normal data:**
   In `generate_simulated_telemetry.py`, nominal `bus_temp_c` follows a sinusoid of amplitude $A = 5.0\text{ }^\circ\text{C}$ and period $T = 94.6163\text{ min}$ ($\omega = 2\pi / 94.6163 \approx 0.06641\text{ rad/min}$). Centered on the steepest rising inflection point ($\cos(\phi - 0.8) = 1$), the deterministic gain over $5$ steps ($\Delta t = 5\text{ min}$) is:
   $$\Delta T_{\max,5} = 2 A \sin\!\left(\frac{5\omega}{2}\right) = 10.0 \times \sin(0.16602) \approx 1.653\text{ }^\circ\text{C}$$
   (and the instantaneous slope $A\omega \approx 0.332\text{ }^\circ\text{C/min}$ exceeds $0.20\text{ }^\circ\text{C/step}$). Because a normal orbital warm-up already gains $\approx 1.65\text{ }^\circ\text{C}$ over 5 steps, the `1.6 degC` threshold sat right inside normal behavior, so whenever Gaussian sensor noise ($0.25\text{ }^\circ\text{C}$) kept 4 of 5 steps above $0.20\text{ }^\circ\text{C}$, normal heating triggered false alarms (`13` flags on `normal_seed11`).

2. **Why the required order is commit code -> tag -> generate hold-out -> run once, and what was wrong with `ss32-freeze-v2`:**
   Committing the detector, baseline, thresholds, and generator first locks the entire evaluation pipeline before any unseen hold-out trajectories exist. Tagging that exact commit next creates an immutable reference (`git show <tag>`) proving which code was frozen. Generating and evaluating the hold-out set once after tagging prevents post-hoc threshold tuning or seed selection on hold-out results.
   In `ss32-freeze-v2`, the tag was attached to commit `529af85` (20:34:52), which still contained the old detector (`drift window 8, delta 3.5`) and old generator; `holdout_results.csv` was committed in `36b7691` (20:41:40), whereas the updated detector, thresholds (`6 / 0.2 / 1.6`), and `run_evaluation.py` were only committed later in `fc574ae` (20:45:56). Consequently, the tag did not freeze the code that actually generated those results.

3. **Why `12/12` on seeds `301`–`312` (and `401`–`412`) does not prove the detector works on a real satellite, and what data is needed to find out:**
   Both the synthetic data generator (`generate_simulated_telemetry.py`) and the orbit baseline (`orbit_baseline.json`) were written by the same author around the same simplified sinusoidal thermal/power equations and fixed epoch (`2026-11-27T00:00:00Z`). Passing `12/12` verifies internal consistency between the detector rules and the simulation model, not real-world flight performance.
   To validate the detector for a real satellite, we would need multi-day/multi-season historical flight telemetry (or high-fidelity FlatSat/engineering-model runs), actual orbital ephemeris/TLE propagation plus eclipse/beta-angle states to align orbital phase dynamically, and labeled ground-pass and spacecraft anomaly logs from operations.
