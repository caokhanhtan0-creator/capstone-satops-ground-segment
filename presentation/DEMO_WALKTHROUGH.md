# Demonstration Walkthrough (`presentation/DEMO_WALKTHROUGH.md`)

This numbered screenshot sequence captures real terminal windows running the offline Session 36 demonstration inside a fresh clone of the public repository (`capstone-satops-ground-segment`). The unedited raw stdout from running `presentation/demo_e3.py` in that clean clone is saved in [`presentation/demo_e3_output.txt`](demo_e3_output.txt).

---

## Screenshot 1 — Clean Public Clone & Offline `pytest` Suite
![Screenshot 1: Clean Public Clone and Offline Pytest](demo_screenshots/01_public_clone_pytest.png)

**Caption:** Real terminal capture inside a fresh clone of `https://github.com/caokhanhtan0-creator/capstone-satops-ground-segment.git` showing `git remote -v`, the single-commit `HEAD`, and `env -u ANTHROPIC_API_KEY .venv/bin/python -m pytest $(find . -maxdepth 3 -name 'test_*.py' | sort) -q` completing with `198 passed` offline.

---

## Screenshot 2 — Real Execution of `presentation/demo_e3.py` (Svalbard Outage `E3`)
![Screenshot 2: Real Execution of presentation/demo_e3.py](demo_screenshots/02_demo_e3_execution.png)

**Caption:** Real terminal capture running `.venv/bin/python presentation/demo_e3.py` (`simulated`), printing `outcome : PASSED`, `scheduled_passes : 14`, `completed_passes : 12`, `failed_passes : 2`, `usable_contact_min : 79.67`, `lost_contact_min : 14.83`, `total_capacity_mb : 18.3552`, `hk_delivered_mb : 0.5000`, `hk_backlog_mb : 0.0000`, `payload_delivered_mb : 17.8552`, `payload_backlog_mb : 30.1448`, `detector_flags : 0`, `dashboard_overall_level: success`, and all `PASSED` manifest stages (matching [`presentation/demo_e3_output.txt`](demo_e3_output.txt)).

---

## Screenshot 3 — Generated `E3` Twin Outage Rows & Priority Downlink Queue JSON
![Screenshot 3: Generated E3 Twin Outage Rows and Downlink Queue JSON](demo_screenshots/03_demo_e3_artifacts.png)

**Caption:** Real terminal capture inspecting the output files produced by `presentation/demo_e3.py` under `/tmp/capstone_demo_e3/demo_e3_svalbard_outage/`: `twin_passes_simulated.csv` (showing completed passes and the two Svalbard passes marked `STATION_OFFLINE_AT_AOS`) and `downlink_queue_simulated.json` (showing `hk_delivered_mb: 0.5`, `hk_backlog_mb: 0.0`, `payload_delivered_mb: 17.8552`, `payload_backlog_mb: 30.1448`, and `completed_images: 2`).
