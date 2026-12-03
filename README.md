
# Satellite Operations Capstone & Ground-Segment Pipeline (`capstone-satops-ground-segment`)

An end-to-end ground-segment operations repository combining real VHF satellite capture/beacon decoding with a verified `500.0 km` Sun-synchronous CubeSat Capstone simulation (`capstone-v1.1`).

* **What this is:** A modular ground-operations system covering pass prediction, conflict-free antenna scheduling, ground-network fault simulation, priority downlink budgeting, telemetry anomaly detection, health dashboarding, and rule-validated incident reporting.
* **What is real:** The decoded CELESTA (ROBUSTA-1U) AX.25 beacon frame from SatNOGS observation `#6357042` (`beacon-decode/`), `8` recorded RTL-SDR VHF passes of METEOR-M2 3 and METEOR-M2 4 (`2` attended in Session 23, `6` unattended in Session 24; `satops-pipeline/evidence/`), none of which produced a decoded LRPT frame, and all Python pipeline, scheduler, twin, detector, dashboard, and validator code (`198` passing unit/integration tests).
* **What is simulated / placeholder:** The Capstone `500.0 km` SSO spacecraft orbit (`CAPSTONE-500KM-SSO-STANDIN`), `240`-step telemetry traces, and mission link/buffer/channel parameters (`38.4 kbps`, `0.80` efficiency, `0.50 MB/day` housekeeping, `6` images/day × `8.0 MB`, `128.0 MB` buffer, `48 h` TLE staleness limit) are **`simulated`** and **`placeholder`** design values.

---

## Status Table (12 Capstone Operational Requirements)

Every requirement in `capstone/CAPSTONE_SCOPE.md` §4 is verified by a committed command and raw output file under `capstone/evidence/`:

| ID | Requirement Summary | Status | Raw Evidence File |
| --- | --- | --- | --- |
| `REQ-C1` | Conflict-free ground station pass schedule above `10.0 deg` elevation mask | **PASS** | [`capstone/evidence/REQ-C1.txt`](capstone/evidence/REQ-C1.txt) |
| `REQ-C2` | Stale TLE detection above `48 h` (`placeholder`) threshold & fail-closed age validation | **PASS** | [`capstone/evidence/REQ-C2.txt`](capstone/evidence/REQ-C2.txt) |
| `REQ-C3` | Station outage handling (`AT_AOS` and `MID_PASS` partial credit) without crash | **PASS** | [`capstone/evidence/REQ-C3.txt`](capstone/evidence/REQ-C3.txt) |
| `REQ-T1` | Simulated telemetry ingestion and channel limit classification (`placeholder` limits) | **PASS** | [`capstone/evidence/REQ-T1.txt`](capstone/evidence/REQ-T1.txt) |
| `REQ-T2` | Explicit timestamp freshness classification (`FRESH` / `STALE` / `UNKNOWN`) | **PASS** | [`capstone/evidence/REQ-T2.txt`](capstone/evidence/REQ-T2.txt) |
| `REQ-T3` | Explicit `placeholder` and `simulated` labelling across Capstone documentation | **PASS** | [`capstone/evidence/REQ-T3.txt`](capstone/evidence/REQ-T3.txt) |
| `REQ-A1` | Anomaly detection within `900 s` (`15 min`) of fault onset across seeded scenarios | **PASS** | [`capstone/evidence/REQ-A1.txt`](capstone/evidence/REQ-A1.txt) |
| `REQ-A2` | At most `1` false alarm per `4 h` nominal run and `0` flags on benign decoy runs | **PASS** | [`capstone/evidence/REQ-A2.txt`](capstone/evidence/REQ-A2.txt) |
| `REQ-A3` | Assistant validator rejection of invented numbers absent from evidence packet (`Rule 2`) | **PASS** | [`capstone/evidence/REQ-A3.txt`](capstone/evidence/REQ-A3.txt) |
| `REQ-O1` | Daily net downlink capacity vs. generated data volume and backlog calculation | **PASS** | [`capstone/evidence/REQ-O1.txt`](capstone/evidence/REQ-O1.txt) |
| `REQ-O2` | Housekeeping downlink prioritized over bulk imaging payload under capacity deficit | **PASS** | [`capstone/evidence/REQ-O2.txt`](capstone/evidence/REQ-O2.txt) |
| `REQ-O3` | Source file, script, or command citation for every quantitative claim in scope | **PASS** | [`capstone/evidence/REQ-O3.txt`](capstone/evidence/REQ-O3.txt) |

---

## Quick Start

Tested on **Ubuntu Linux (`x86_64`)** with **Python `3.11.13`**.

* **Cross-platform components (Linux / macOS / Windows with Python 3.11):** `capstone/`, `fleet-scheduling/`, `ground-network-twin/`, `health-monitoring/`, `anomaly-scenario/`, `anomaly-assistant/`, `starlink-case-study/`, and `telemetry-dashboard/`.
* **Linux-only component:** `satops-pipeline/` (live RF capture supervisor uses Linux `fcntl.flock` file locks, `timedatectl` NTP checks, `systemd-inhibit`, and `rtl-sdr`/`satdump` CLI tools).

Run these exact commands in a clean directory:

```bash
# 1. Clone the release tag
git clone --depth 1 https://github.com/caokhanhtan0-creator/capstone-satops-ground-segment.git
cd capstone-satops-ground-segment

# 2. Create a clean Python 3.11 virtual environment and install dependencies
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# 3. Run the full test suite (offline, zero API keys required)
env -u ANTHROPIC_API_KEY .venv/bin/python -m pytest $(find . -maxdepth 3 -name "test_*.py" | sort) -v

# 4. Run the end-to-end Capstone simulation (RAAN=45.0 deg, TLE age 6.0 h, seed 11)
env -u ANTHROPIC_API_KEY .venv/bin/python capstone/integration/run_capstone.py \
  --run-id quickstart_nominal \
  --out-dir /tmp/capstone_quickstart \
  --raan-deg 45.0 \
  --tle-age-hours 6.0 \
  --telemetry-seed 11

cat /tmp/capstone_quickstart/quickstart_nominal/manifest.json

```

*(Note for Ubuntu/Debian systems where `python3.11-venv` is not pre-installed: create the environment with `python3.11 -m venv --without-pip .venv && PYTHONPATH=/usr/lib/python3/dist-packages .venv/bin/python -m pip install --ignore-installed pip` before running `.venv/bin/pip install -r requirements.txt`.)*

---

## Architecture & Repository Layout

Detailed file schemas and component invariants are documented in [`ARCHITECTURE.md`](ARCHITECTURE.md) and [`capstone/integration/INTERFACES.md`](capstone/integration/INTERFACES.md).

```text
Stand-in TLE (Stage 1) -> Pass Windows CSV (Stage 2) -> Conflict-Free Schedule JSON (Stage 3)
  -> Ground Network Twin CSV/Log (Stage 4) -> Priority Downlink Queue JSON (Stage 5)
  -> Store-and-Forward Telemetry CSV <= LOS (Stage 6) -> Detector + Dashboard + Validator JSON (Stage 7)
  -> Fail-Closed Run Manifest JSON (Stage 8)

```

| Folder / File | Origin Session | Purpose |
| --- | --- | --- |
| `capstone/` | Sessions 31–34 | Capstone scope (`CAPSTONE_SCOPE.md`), orbit/budget scripts (`scope_numbers/`), simulated telemetry generator & detector (`telemetry/`), end-to-end integration runner (`integration/`), and raw requirement evidence (`evidence/`). |
| `satops-pipeline/` | Sessions 23–24 | Automated 6-stage Linux VHF pass capture and SatDump LRPT decoding pipeline (`plan.py` -> `trigger.py` -> `capture.py` -> `decode.py` -> `check.py` -> `store.py`) with atomic JSON state and crash recovery. |
| `telemetry-dashboard/` | Sessions 14–15, 32, 34 | Streamlit health monitoring UI (`app.py`, `status.py`, `limits.json`) enforcing never-all-green banners on stale, empty, missing-column, or out-of-range telemetry. |
| `health-monitoring/` | Sessions 17–18 | Baseline channel statistics and rule-based health-check scripts (`health_check.py`). |
| `anomaly-scenario/` | Sessions 19–20 | Staged anomaly simulation datasets (`stage1.csv`, `stage2.csv`) and operator response documentation. |
| `anomaly-assistant/` | Sessions 25–27, 33 | Evidence packet builder (`evidence.py`), delimiter-safe prompt builder (`prompt.py`), deterministic 7-rule validator (`validate.py`), and zero-key offline fallback (`client.py`). |
| `fleet-scheduling/` | Session 28 | Weighted interval dynamic-programming pass scheduler (`scheduler.py`) for multi-station conflict resolution. |
| `ground-network-twin/` | Session 30 | Discrete-event ground station execution twin (`twin.py`) supporting antenna lead times, prediction error margins, and mid-pass station outages. |
| `starlink-case-study/` | Session 29 | Orbital shell classification and outlier analysis on public CelesTrak Starlink TLE data (`starlink_20261125T091933Z.tle`). |
| `beacon-decode/` | Session 13 | Real CELESTA (ROBUSTA-1U) AX.25 beacon frame extraction (`hexdump_baseline.txt`, `BEACON_DECODE.md`). |
| `scripts/` | Sessions 4–12 | Utility scripts for orbit visualization and COSMOS health checks. |
| `archive/` & `history/` | Sessions 1–22, 34 | Archived obsolete NOAA-19 APT scripts (`archive/noaa-apt-obsolete/`) and early Phase 1–2 internship notes (`history/`). |

---

## Results (`simulated` & `placeholder` Labels)

### Verified Strengths

* **Full automated test suite (`capstone/evidence/FULL_TEST_SUITE.txt`):** `198 passed, 2 warnings in 58.13s` (`0` skipped) across `31` test modules in a clean clone and fresh virtual environment with no API key (instructor run, Python 3.12; the author's own run on Python 3.11 gave `195 passed` before the 3 new REQ-T3/O3 checker tests were added).
* **24-hour contact & downlink capacity (`capstone/scope_numbers/raw_output.txt`, `budget_output.txt`, `simulated` / `placeholder`):** Across 3 sampled orbital phases (`RAAN = 45, 135, 250 deg`, `10.0 deg` elevation mask), the 3-station network provides `14–17` conflict-free passes (`94.50–99.00 min/day`) and `21.77–22.81 MB/day` net downlink capacity (`21.7728 MB` at `RAAN = 45 deg`).
* **Housekeeping priority under capacity stress (`capstone/evidence/REQ-O2.txt`, `simulated` / `placeholder`):** In `E4` (downlink rate halved to `19.2 kbps`, total capacity `10.8864 MB`), `100%` of priority housekeeping (`0.5000 MB`, `0.0 MB` backlog) is delivered before payload bytes.
* **Anomaly detection latency & false-alarm control (`capstone/telemetry/holdout_r2_results.csv`, `dev_results.csv`, `simulated`):** On the frozen `ss32-freeze-r2` detector, `10/10` hold-out faults (`401–412`) were detected within `360 s` (requirement `<= 900 s`) with `2/2` decoys quiet and `0` false alarms.

### Honest Constraints & Worse-Than-Ideal Numbers

* **Daily payload downlink deficit (`capstone/scope_numbers/budget_output.txt`, `placeholder`):** Generating `6` images/day × `8.0 MB` + `0.50 MB/day` housekeeping (`48.50 MB/day`) exceeds net daily downlink (`21.77–22.81 MB/day`) by `25.69–26.73 MB/day`, requiring onboard capture throttling (`2–3` images/day) to avoid overflowing the `128.0 MB` payload buffer.
* **Orbital contact gap dominates operator awareness latency (`capstone/integration/out/nominal_raan45_s11/`, `test_integration_review_r1.py`, `simulated`):** While `detector.py` flags faults within `60–360 s` of data timestamp (`REQ-A1`), store-and-forward delivery means operators learn of a fault only at the next ground pass AOS (`7590 s` in `E5` and `8790 s` in `E6`).
* **Live LRPT capture yield (`satops-pipeline/evidence/unattended_run_1/catalogue.jsonl`, real hardware):** the Session 24 unattended 48-hour run scheduled and recorded `6` METEOR-M2 3 / M2 4 passes; all `6` are `FAILED`. The two attended Session 23 passes (`satops-pipeline/BUILD_NOTES.md`) also gave `0` CADU frames. So `0/8` passes decoded. The scheduling, locking and logging worked; the radio/decode side did not, and the cause is **not established** (candidates not yet separated: `FC0013` tuner gain limit, indoor whip antenna, decode mode, a satellite not transmitting).

**Hypothesis on `0/8` live LRPT decodes (unmeasured — next test defined):** My best current hypothesis is that the receiver chain lacked sufficient signal-to-noise ratio (`NOSYNC BER 0.41` and `SNR 0.00 dB` in `satops-pipeline/evidence/unattended_run_1/timed_decode_verify.txt`) due to attenuation and multipath from the indoor vertical whip antenna combined with the `Fitipower FC0013` tuner's `19.7 dB` gain ceiling, rather than SatDump failing to read the `.cs16` file. The first test I will run next is an offline re-decode of the existing `METEOR-M2_3_20261121T020850Z` `.cs16` recording with `meteor_m2-x_lrpt_80k` (to rule out a symbol-rate/pipeline mode mismatch at zero cost), followed by a single-variable outdoor pass capture replacing only the indoor whip with a horizontal V-dipole antenna while holding the dongle and gain fixed.

---

## Limitations

See [`LIMITATIONS.md`](LIMITATIONS.md) for the complete list. Key boundaries:

* `detector.py` misses gradual sub-threshold drift inside nominal bands and unmodelled multi-subsystem fault modes.
* Frozen hold-out seeds (`301–312` at `ss32-freeze-r1` and `401–412` at `ss32-freeze-r2`) were each evaluated once and must not be reused for tuning.
* All Capstone spacecraft, telemetry, link-rate, and buffer values are `simulated` or `placeholder` design parameters; `downlink_budget.py` resumes payload byte-exactly (`chunk_size_mb = 0.25` is metadata only), and no automated retransmission is triggered after `ground_chain` CRC bursts.

---

## How It Was Built

This project was developed in Python `3.11` using open-source scientific and aerospace libraries (`NumPy`, `Pandas`, `Matplotlib`, `Skyfield`, `Streamlit`, `Plotly`, `pytest`) alongside Linux RF/ground tools (`RTL-SDR`, `SatDump v1.2.2`, `GMAT`, and `Ball Aerospace COSMOS` / `NASA cFS` in early phase exercises). An AI coding assistant generated portions of the code and documentation drafts under my direction and review; every AI-generated change was verified by writing failing tests or hand-computed expected outputs (`EXPECTED.md`) before execution, capturing raw command outputs under `capstone/evidence/`, and running independent fresh-session claims audits (`CLAIMS_CHECK.md`).

---

## Licence & Data Sources

* **Code Licence:** Released under the [MIT License](LICENSE).
* **Data Sources & Provenance:**
* **Capstone Stand-In Orbit (`capstone/scope_numbers/compute_orbit_contacts.py`):** Synthetic stand-in TLE `CAPSTONE-500KM-SSO-STANDIN` (`500.0 km` circular SSO, `97.4018 deg` inclination, epoch `2026-11-27T00:00:00Z`, `simulated`).
* **Ground Station Coordinates (`capstone/CAPSTONE_SCOPE.md` §5):** Public reference coordinates for Hanoi (`21.0285 N, 105.8542 E, 20.0 m`), Svalbard (`78.2232 N, 15.6267 E, 400.0 m`), and Nairobi (`-1.2921 S, 36.8219 E, 1795.0 m`).
* **Real CubeSat Beacon (`beacon-decode/hexdump_baseline.txt`):** Public SatNOGS observation `#6357042` IQ recording of CELESTA (ROBUSTA-1U, callsign `FX6FRB`).
* **Archived TLE Snapshots:** CelesTrak active/Starlink TLE snapshots fetched on `2026-11-19` (`satops-pipeline/evidence/tle_2026-11-19.txt`) and `2026-11-25` (`starlink-case-study/starlink_20261125T091933Z.tle`).
* **Simulated Telemetry & Anomaly Datasets:** Generated deterministically from recorded seeds (`capstone/telemetry/make_data.py`, `anomaly-scenario/`, `health-monitoring/`, `ground-network-twin/`).
