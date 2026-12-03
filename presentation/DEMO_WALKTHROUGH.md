# Demonstration Walkthrough (`presentation/DEMO_WALKTHROUGH.md`)

This numbered screenshot sequence documents an offline, deterministic end-to-end Capstone demonstration executed on a clean working tree (`capstone-satops-ground-segment`). Per Session 36 guidelines, the demonstration uses committed code and deterministic seeds with zero live network calls or API keys, exercising the **Svalbard station outage scenario (`E3`)** from `capstone/integration/test_run_capstone.py`.

---

## Screenshot 1 — Clean Repository & Offline Test Suite Verification
![Step 1: Clean Repository and Offline Test Suite](demo_screenshots/01_clean_repo_and_tests.png)

**Caption:** Verification of a clean repository checkout running the full automated test suite offline (`env -u ANTHROPIC_API_KEY`). All `198` unit and integration tests across `31` modules pass (`198 passed in 36.27s`, recorded in `online-presence/QUICKSTART_PUBLIC_OUTPUT.txt`), confirming that the ground-segment scheduler, network twin, detector, dashboard, and rule-validated assistant execute deterministically without external credentials.

---

## Screenshot 2 — End-to-End Outage Run Configuration (`E3`, `simulated`)
![Step 2: Launch E3 Svalbard Outage Run](demo_screenshots/02_e3_outage_command.png)

**Caption:** Invocation of `run_capstone.py` (`run_pipeline`) for the `500.0 km` Sun-synchronous stand-in orbit (`RAAN = 45.0 deg`, `tle_age_hours = 6.0` `FRESH`, `telemetry_seed = 11` `simulated`) with a `2.5`-hour Svalbard ground station outage injected between `11:00:00Z` and `13:30:00Z` (`39,600 s` to `48,600 s`). Stage 1 validates the TLE age and completes with overall `outcome: PASSED` and `failed_stage: null`.

---

## Screenshot 3 — Stage 4 Ground-Network Twin Outage Accounting (`REQ-C3`, `simulated`)
![Step 3: Stage 4 Ground-Network Twin Outage Passes](demo_screenshots/03_stage4_twin_outage_passes.png)

**Caption:** Output from Stage 4 (`twin_passes_simulated.csv`). Out of `14` conflict-free scheduled passes, `12` complete normally and `2` Svalbard passes fail cleanly at acquisition of signal (`STATION_OFFLINE_AT_AOS`), preserving the conservation invariant `12 + 2 = 14`. Total usable contact decreases by `14.83` minutes (from `94.50` to `79.67` minutes), while Hanoi and Nairobi passes proceed unaffected (`capstone/evidence/REQ-C3.txt`).

---

## Screenshot 4 — Stage 5 Priority Downlink Queue (`REQ-O2`, `simulated` / `placeholder`)
![Step 4: Stage 5 Priority Downlink Queue](demo_screenshots/04_stage5_priority_downlink.png)

**Caption:** Output from Stage 5 (`downlink_queue_simulated.json`). Although the `14.83`-minute Svalbard outage reduces daily net capacity from `21.7728 MB` to `18.3552 MB`, `downlink_budget.py` drains `100%` of priority housekeeping telemetry first (`0.5000 MB` delivered, `0.0000 MB` backlog) and delivers `17.8552 MB` of imaging payload (`2` completed `8.0 MB` images plus `1.8552 MB` partial resume, `30.1448 MB` backlog, `0.0000 MB` dropped inside the `128.0 MB` buffer).

---

## Screenshot 5 — Stage 6–7 Store-and-Forward Cutoff, Detector & Dashboard (`simulated`)
![Step 5: Stage 6-7 Detector and Dashboard](demo_screenshots/05_stage6_7_detector_dashboard.png)

**Caption:** Output from Stages 6 and 7 (`telemetry_analysis_simulated.json`). Stage 6 truncates the `240`-step onboard telemetry trace at pass LOS (`235` delivered rows on `PASS-001` so no future post-LOS rows leak to Earth). Stage 7 confirms `0` false flags on nominal seed `11`, `FRESH` timestamp status, `success` dashboard level, and offline deterministic validation via `anomaly-assistant/validate.py`.

---

## Screenshot 6 — Stage 8 Fail-Closed Run Manifest (`manifest.json`, `simulated`)
![Step 6: Stage 8 Fail-Closed Run Manifest](demo_screenshots/06_stage8_run_manifest.png)

**Caption:** Final Stage 8 audit artifact (`manifest.json`) summarizing all stages (`stage1_tle` through `stage7_detector_dashboard`) with exact artifact filenames, parameter details, and `outcome: PASSED`. Every stage output is explicitly labelled `simulated` to prevent confusion with real hardware captures.
