# Resume Bullets & Project Entry (`presentation/RESUME_BULLETS.md`)

Structured for Satellite Operations Engineer, Ground-Segment Systems Engineer, and Mission Analysis roles. Every skill and metric traces directly to a committed file in `capstone-satops-ground-segment`.

---

## Part 1 — One-Page Resume Section (Concise, Ready to Paste)

**CAO KHANH TAN** — Hanoi, Vietnam  
GitHub: `https://github.com/caokhanhtan0-creator/capstone-satops-ground-segment` | Portfolio: `https://caokhanhtan0-creator.github.io` | LinkedIn: `https://www.linkedin.com/in/caokhanhtan`

### Technical Skills (Verified in Repository)
- **Orbital & Ground Operations Tools:** Ball Aerospace COSMOS (`scripts/cosmos_es_healthcheck.rb`), NASA cFS / OpenSatKit (`anomaly-scenario/rehearse_response.rb`), Skyfield (`capstone/scope_numbers/compute_orbit_contacts.py`), SatDump `v1.2.2` (`satops-pipeline/BUILD_NOTES.md`), RTL-SDR (`satops-pipeline/`), SatNOGS IQ recordings (`beacon-decode/hexdump_baseline.txt`)
- **Languages & Scientific Stack:** Python `3.11`, NumPy, Pandas, Matplotlib, Streamlit, Plotly, `pytest` (`requirements.txt`), Git, Linux (`systemd`, `fcntl.flock`, `timedatectl` NTP/NTPSynchronized checks in `satops-pipeline/`)

### Project Experience
**Satellite Ground-Segment Operations & Anomaly Detection Capstone** (`capstone-satops-ground-segment`)  
*End-to-end ground operations pipeline combining real VHF RF capture/beacon decoding with a verified `500.0 km` Sun-synchronous CubeSat simulation.*

- **Designed** a `500.0 km` circular Sun-synchronous CubeSat reference mission (`97.4018 deg` inclination, `10.0 deg` mask) using Skyfield; quantified `14–17` conflict-free daily passes (`94.50–99.00 min/day`, `21.77–22.81 MB/day` net capacity at `38.4 kbps` `placeholder`) across Svalbard, Hanoi, and Nairobi (`capstone/scope_numbers/raw_output.txt`, `budget_output.txt`).
- **Built** and verified Ball Aerospace COSMOS and OpenSatKit/cFS telemetry/telecommand link-check rehearsals (`CFE_ES NOOP`) and forced-abort negative testing (`rehearse_response.rb`), enforcing read-only ground constraints and zero unvalidated uplink commanding (`DECISIONS.md`, `anomaly-assistant/validate.py`).
- **Integrated and verified** a weighted-interval dynamic-programming pass scheduler (`fleet-scheduling/scheduler.py`) and discrete-event ground-network twin (`ground-network-twin/twin.py`); tested against `2.5`-hour station outages (`E3`: `12` completed + `2` failed passes preserved) and stale TLEs (`> 48.0 h` automatically switches to `15.0 s` AOS/LOS safety margins in `E2`) (`capstone/evidence/REQ-C1.txt`, `REQ-C2.txt`, `REQ-C3.txt`).
- **Built** a priority store-and-forward downlink queue (`capstone/integration/downlink_budget.py`) that drains housekeeping telemetry ahead of imaging payload (`8.0 MB/image` `placeholder`) with byte-exact multi-pass resume and `128.0 MB` FIFO eviction; verified `100%` housekeeping delivery (`0.50 MB`, `0.0 MB` backlog) even when downlink rate was halved to `19.2 kbps` in simulated test `E4` (`capstone/evidence/REQ-O2.txt`).
- **Built** an automated 6-stage Linux VHF capture and SatDump LRPT pipeline (`satops-pipeline/`) with `timedatectl` NTP clock-sync guards, `fcntl.flock` locks, and atomic JSON state recovery; decoded a real CELESTA (ROBUSTA-1U) AX.25 beacon frame from a SatNOGS IQ recording (`#6357042`, `beacon-decode/`) and documented `0/8` live METEOR-M2 3/M2 4 LRPT decodes (`NOSYNC BER 0.41`) without overstating unverified root causes (`CLAIMS_CHECK.md` #7–#8).
- **Integrated and verified** a deterministic telemetry anomaly detector (`capstone/telemetry/detector.py`) combining band limits with orbit-phase baseline residual drift (`>= 1.0 degC` for `3` rows in `orbit_baseline.json`), counter-stall, `ground_chain` CRC isolation, and store-and-forward LOS cutoff (`235/240` rows on `PASS-001`); verified on a single-use frozen hold-out set (`seeds 401–412`, `simulated`), catching `10/10` faults within `360 s` (`<= 900 s` requirement) with `0` false alarms while outperforming a static range-only control that missed `4/10` faults (`capstone/telemetry/holdout_r2_results.csv`).
- **Built** a never-all-green Streamlit health dashboard (`telemetry-dashboard/`) and an offline, 7-rule regex/schema-validated incident assistant (`anomaly-assistant/validate.py`) that blocks invented numbers and uplink commands; documented all boundaries in `LIMITATIONS.md` and verified the entire repository with `198` passing automated tests (`capstone/evidence/FULL_TEST_SUITE.txt`).

---

## Part 2 — Master Archive Version (Full Evidence Mapping for Tailoring)

- **Orbit & Link Budget Analysis (`capstone/scope_numbers/`):**
  - *Action & Object:* Designed `500.0 km` SSO reference orbit (`97.4018 deg` inclination, `94.6163 min` period, `10:30` LTAN) and evaluated multi-station contact geometry across `RAAN = 45, 135, 250 deg` (`10.0 deg` mask).
  - *Verification & Result:* Verified via `compute_orbit_contacts.py` and `compute_data_budget.py` (`simulated` / `placeholder`), quantifying a `25.69–26.73 MB/day` payload shortfall (`48.50 MB/day` generated vs. `21.77–22.81 MB/day` net capacity) and `179.83–187.11 MB` 7-day backlog.
- **Ground Station Scheduling & Network Twin (`fleet-scheduling/`, `ground-network-twin/`, `capstone/integration/`):**
  - *Action & Object:* Integrated dynamic-programming interval scheduling (`P3_best_value` and `P4a_margin_15s`) with a discrete-event ground execution twin supporting mid-pass (`STATION_OUTAGE_MID_PASS`, partial byte credit `0.3456 MB` at `90 s`) and at-AOS (`STATION_OFFLINE_AT_AOS`) outages.
  - *Verification & Result:* Verified via `REQ-C1.txt`, `REQ-C2.txt`, `REQ-C3.txt`, and `test_integration_review_r1.py` (`simulated`), proving fail-closed rejection of `NaN`/negative/`inf` TLE ages and `100%` pass conservation (`completed + failed == scheduled`).
- **Live RF Capture, SatNOGS Beacon Decoding & Failure Diagnosis (`satops-pipeline/`, `beacon-decode/`):**
  - *Action & Object:* Built a crash-safe Linux RF supervisor (`plan.py -> trigger.py -> capture.py -> decode.py -> check.py -> store.py`), migrated targets from decommissioned NOAA APT to `137.900 MHz` METEOR-M2 3/M2 4 LRPT, and decoded a real CELESTA (ROBUSTA-1U) AX.25 beacon frame from a SatNOGS IQ recording (`#6357042`).
  - *Verification & Result:* Verified atomic state recovery and `timedatectl` NTP clock-sync gating via `satops-pipeline/logs/hardening_tests.log` and `fault_tests.log` (`real` hardware/OS), while documenting `0/8` live LRPT frame decodes (`satops-pipeline/evidence/unattended_run_1/catalogue.jsonl`).
- **Telemetry Anomaly Detection, Store-and-Forward Cutoff & Safe AI Triage (`capstone/telemetry/`, `telemetry-dashboard/`, `anomaly-assistant/`):**
  - *Action & Object:* Integrated and verified store-and-forward LOS truncation (`235/240` rows delivered on `PASS-001`), orbit-baseline residual drift (`orbit_baseline.json`), `ground_chain` vs. `spacecraft` domain isolation, never-green dashboard escalation (`status.py` + `run_capstone.py`), and a deterministic 7-rule validator (`validate.py`) with zero-key offline fallback (`client.py`).
  - *Verification & Result:* Verified across `198` passing pytest checks (`capstone/evidence/FULL_TEST_SUITE.txt`), `10/10` hold-out fault detections in `<= 360 s` with `0` false alarms (`holdout_r2_results.csv`, `simulated`), and `0` false-green banners on corrupted/stale/empty CSVs (`SPOTCHECK_DASHBOARD.txt`).
