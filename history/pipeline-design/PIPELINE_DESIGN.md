# Automated Meteor-M LRPT Capture-to-Store Pipeline Design (`PIPELINE_DESIGN.md`)

**Author:** khanhtan  
**Date:** 2026-11-16  
**Target Station:** Hanoi, Vietnam (`21.03° N, 105.85° E`)  
**Hardware Baseline (as designed):** RTL2832U + R820T2 USB SDR (1PPM TCXO), V-dipole antenna (~53–54 cm legs, 120° apex, East–West orientation), Linux NVMe host (`/dev/nvme0n1p8`, 235 GiB available). **As used for the Session 23 real passes:** the dongle enumerates an FC0013 tuner (max gain 19.7 dB) and the antenna was the vertical telescopic whip, not the V-dipole (see BUILD_NOTES.md). Any result from those passes is for that hardware, not the baseline above.  
**Baseline & Evidence References:** Manual procedure in `PIPELINE.md` (Session 8); verified SatDump CLI/output evidence in `pipeline-design/satdump_evidence.txt`

---

## 0. Revision: Target Change (2026-11-18)

NOAA-15, -18 and -19 stopped transmitting in 2025 (NOAA OSPO; my own APT images from 2026-09-04 and 2026-11-17 show only static, `satdump_evidence.txt` §7). The target changes to Meteor-M N2-3 (57166) and N2-4 (59051) LRPT, checked alive in `satdump_evidence.txt` §8.

**Unchanged:** planning (§3.2 numbers were computed for NOAA and are kept as a record, not re-derived), trigger guards, locks, capture, sidecar/catalogue schema, storage, retention, logging and the exit-code contract.

**Changed:**
- `satellites` in config: Meteor-M names, NORAD IDs, `137900000` Hz, SatDump pipeline `meteor_m2-x_lrpt` (from my SatDump v1.2.2 pipeline list).
- Stage 4 decode runs `satdump <pipeline_id> baseband`; products are `meteor_m2-x_lrpt.cadu`, `MSU-MR/` and `dataset.json`, not `APT-A.png`.
- Stage 5 check: the APT metrics (two lines per second, pixel spread 3/12/30, `dataset.json` satellite/timestamp match) are **removed**. The main gate is the decoded frame count `cadu_bytes // 1024` (1024-byte CADU from `/usr/share/satdump/pipelines/Meteor-M.json`). Noise measured 0 frames (`satdump_evidence.txt` §8.4). `min_cadu_frames = 100` is a placeholder until a known-good LRPT pass exists.
- Reason codes `noise_like_image`, `satellite_id_mismatch` and `partial_or_noisy_image` are removed; v1 has **no DEGRADED outcome** for LRPT (a partial-lock rule needs real partial passes to define).
- The 2026-09-04 PNGs are no longer a 'known good' fixture. **There is no known-good LRPT recording yet**, so the full offline replay test stays BLOCKED.

**Implementation differences found while building (Session 23):**
- v1 code decodes **synchronously** inside `supervisor.py` (capture -> decode -> check -> store, one pass at a time), not in the detached background chain described in §4. Consequence: a decode that overruns the gap to the next pass delays that pass's trigger. The background chain is deferred to Session 24 (TODO #2).
- `capture.py` accepts `{out_file}` in `--capture-cmd-override` so dry runs write where a real capture would.
- `decode.py` (`instructor-solution-23-r3`) runs SatDump inside `state/satdump_cli/` with a local `settings.json` disabling automatic TLE downloads (`Never`) and passes absolute paths for the input `.cs16` file and output `products/` directory.

## 1. Goal and Definition of Unattended

### 1.1 Engineering Goal
Automate the manual six-step NOAA APT reception workflow documented in `PIPELINE.md` (TLE refresh, pass selection, SDR recording, APT demodulation/decoding, quality verification, and structured archival) so that polar-orbiting weather satellite passes are captured reliably without operator presence.

### 1.2 Working Definition of "Unattended"
Starting from an upcoming pass list computed and filtered by the pipeline itself, a full satellite pass is captured, decoded, quantitatively checked, and stored with **zero human keyboard, mouse, or physical intervention** between a stated supervisor start timestamp and the completion of storage, and the resulting UTC log files and JSON sidecar prove every stage's execution and outcome.

### 1.3 Grounding & Alignment with Existing Repository (`PIPELINE.md` & `satdump_evidence.txt`)
- **Consistent with `PIPELINE.md`:** Retains the three NOAA APT frequencies (`137.6200 MHz` for NOAA-15, `137.9125 MHz` for NOAA-18, `137.1000 MHz` for NOAA-19), manual SDR gain control (AGC disabled, ~30–40 dB), bias-tee disabled, and the **`>= 30.0°`** maximum elevation quality threshold.
- **Verified against Installed SatDump v1.2.2 (`pipeline-design/satdump_evidence.txt`):**
  1. `satdump record <out_no_ext> --source rtlsdr --samplerate 1.024e6 --frequency <HZ> --gain 35 --baseband_format cs16 --timeout <SEC>` records 16-bit complex `cs16` baseband directly from the RTL-SDR (`RECORD_EXIT_CODE=0`, `466 MiB` for `120 s`).
  2. Decoding `120 s` of real off-pass RF noise (`137.9125 MHz`) offline with `satdump noaa_apt baseband` exits with code `0`, writes full-sized PNGs (`APT-A.png`: `426,585 bytes`, `909 x 238` px, `I;16`) with high 8-bit pixel standard deviation (`45.73`), and writes `"satellite": "NOAA"` and `"timestamp": -1.0` in `dataset.json`.
  3. On a real pass decoded **live** (`2026-09-04_07-35_noaa_apt_137.912 MHz`), SatDump produces `16-bit` grayscale (`I;16`) PNGs (`APT-A.png`, `5,114,284 bytes`, `909 x 3085` px, 8-bit `std = 13.74`), `"satellite": "NOAA-18"`, and a positive Unix epoch `"timestamp": 1788507327.0` in `dataset.json`.
  4. On a real `NOAA-18` pass (`Max El 57.6°`, `1044 s`, `4.0 GiB` `.cs16`) recorded on `2026-11-17` and decoded **offline** via `satdump noaa_apt baseband`, SatDump exits with code `0`, writes `APT-A.png` (`3.6 MiB`, `909 x 2086` px, `I;16`, 8-bit `std = 45.50` due to uncalibrated auto-white-balance), and writes generic `"satellite": "NOAA"` and `"timestamp": -1.0` in `dataset.json` (`satdump_evidence.txt` §6).
- **Deliberate Design Updates vs. `PIPELINE.md`:**
  1. Mandates **`1.024 MS/s` (`cs16`)** instead of `2.4 MSPS` to halve raw baseband disk consumption while preserving full APT signal fidelity (~34 kHz RF bandwidth).
  2. Mandates **recording raw IQ first** (`satdump record`) followed by offline decoding (`D4`) so decoder failures can be replayed without losing the pass.

---

## 2. Environment Assumptions

The pipeline software cannot manipulate physical hardware or external infrastructure. The following operational assumptions must hold true for unattended operation, along with how the pipeline detects and logs violations using the controlled vocabulary in §7.1:

| # | Environment Assumption | Consequence if Broken | Software Detection & Response |
| :-: | :--- | :--- | :--- |
| **EA-2** | **USB SDR Connection & Kernel Blacklist:** The RTL2832U + R820T2 dongle is physically plugged into a USB port, `dvb_usb_rtl28xxu` remains blacklisted, and the user has `plugdev` USB permissions. | SDR capture tool fails immediately with device-not-found or `usb_claim_interface` busy error. | Stage 2 (`TRIGGER`) runs a pre-pass device probe (`rtl_test -t` or equivalent); if absent or busy, aborts capture and marks pass `SKIPPED` (`reason: dongle_unavailable`). |
| **EA-3** | **Continuous AC Power & Suspend Disabled:** Host machine remains powered on AC and OS sleep/suspend is inhibited during scheduled windows. | Machine enters sleep mid-wait or mid-pass; capture is missed entirely or truncated. | On startup/wake, Stage 2 compares current UTC clock against missed pass windows and logs any missed passes as `FAILED` (`reason: missed_pass_window`). |
| **EA-4** | **Accurate NTP System Clock:** Host system clock is synchronized via NTP (`System clock synchronized: yes`, `NTP service: active`, hardware RTC in UTC). | Capture starts early or late relative to true satellite horizon transit, cutting off top or bottom of the APT image. | Stage 2 checks `timedatectl` sync status prior to capture; marks `SKIPPED` (`reason: host_clock_unsynced`) if unsynchronized. |
| **EA-5** | **Network Connectivity for TLE Refresh:** Internet access is available at least once every 24–48 hours to fetch updated NOAA TLEs from Celestrak. | Orbital predictions drift over days, causing AOS/LOS timing errors that exceed start/stop margins. | Stage 1 (`PLAN`) checks per-satellite TLE epoch age at `aos_utc`; reuses cached TLE up to 72 hours (`config.json`), and marks passes `SKIPPED` (`reason: tle_stale_or_unavailable`) if age > 72 hours. |
| **EA-6** | **Sufficient Free NVMe Storage:** Target filesystem (`/dev/nvme0n1p8`) maintains sufficient free space above minimum safety threshold. | Capture fills disk mid-pass, crashing the recorder and potentially destabilizing the host OS. | Stage 2 enforces a strict free-space guard (`free_bytes >= 2 * expected_iq_bytes + min_free_safety_gib * 1024^3`); marks `SKIPPED` (`reason: insufficient_disk_space`) if insufficient. |

---

## 3. Requirements and Numbers

### 3.1 Host & Clock Verification (Measured 2026-11-13)
- **Filesystem Capacity (`df -h .`):** `/dev/nvme0n1p8` — Total `293G`, Used `44G`, Available **`235G`** (`16%` used).
- **System Clock (`timedatectl status`):** Timezone `Asia/Ho_Chi_Minh (+0700)`, `System clock synchronized: yes`, `NTP service: active`, `RTC in local TZ: no` (RTC operates in UTC).

### 3.2 24-Hour Pass Schedule Analysis (Hanoi: `21.03° N, 105.85° E`)
Gpredict pass predictions for **NOAA-15, NOAA-18, and NOAA-19** over the 24-hour window `2026-11-13 02:06:00 UTC` to `2026-11-14 02:06:00 UTC` (minimum elevation threshold **$\text{Max El} \ge 30.0^\circ$**):

| # | Satellite | AOS (UTC) | TCA (UTC) | LOS (UTC) | Duration | Max El | Pipeline Action & Reason |
| :-: | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | **NOAA-15** | `2026-11-13 03:33:14` | `03:40:26` | `03:47:38` | `00:14:24` (864 s) | `32.28°` | **`SKIPPED`** (`overlap_lower_elevation`) — Overlaps by 168 s raw (288 s w/ margins) with higher-elevation NOAA-19 pass (`88.31°`). |
| 2 | **NOAA-19** | `2026-11-13 03:44:50` | `03:52:44` | `04:00:38` | `00:15:48` (948 s) | `88.31°` | **`SCHEDULED` (#1)** — Highest elevation pass; wins overlap conflict. |
| 3 | NOAA-19 | `2026-11-13 05:27:41` | `05:32:34` | `05:37:28` | `00:09:47` (587 s) | `6.56°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |
| 4 | **NOAA-18** | `2026-11-13 08:04:01` | `08:11:44` | `08:19:27` | `00:15:26` (926 s) | `54.59°` | **`SCHEDULED` (#2)** — Meets threshold; no conflict. |
| 5 | NOAA-18 | `2026-11-13 09:45:54` | `09:51:52` | `09:57:50` | `00:11:56` (716 s) | `12.09°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |
| 6 | NOAA-15 | `2026-11-13 13:04:46` | `13:10:17` | `13:15:48` | `00:11:02` (662 s) | `10.14°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |
| 7 | **NOAA-15** | `2026-11-13 14:41:58` | `14:49:29` | `14:57:00` | `00:15:02` (902 s) | `59.64°` | **`SCHEDULED` (#3)** — Meets threshold; ends 183 s before NOAA-19 AOS (63 s gap w/ margins). |
| 8 | **NOAA-19** | `2026-11-13 15:00:03` | `15:07:45` | `15:15:27` | `00:15:24` (924 s) | `58.02°` | **`SCHEDULED` (#4)** — Meets threshold; requires dongle release immediately after Pass #7. |
| 9 | NOAA-19 | `2026-11-13 16:42:41` | `16:48:28` | `16:54:16` | `00:11:35` (695 s) | `10.39°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |
| 10 | **NOAA-18** | `2026-11-13 19:19:40` | `19:27:12` | `19:34:45` | `00:15:05` (905 s) | `36.79°` | **`SCHEDULED` (#5)** — Meets threshold; no conflict. |
| 11 | NOAA-18 | `2026-11-13 21:00:58` | `21:07:48` | `21:14:37` | `00:13:39` (819 s) | `18.32°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |
| 12 | NOAA-15 | `2026-11-14 01:29:53` | `01:35:19` | `01:40:45` | `00:10:52` (652 s) | `9.00°` | `SKIPPED` (`below_min_elevation`) — Below `30.0°` Max El threshold. |

- **Summary Counts:** 12 total passes in 24 hours $\rightarrow$ **6 passes** meet $\text{Max El} \ge 30.0^\circ$ $\rightarrow$ **1 overlap conflict** (`NOAA-15` vs. `NOAA-19` at `03:44 UTC`) $\rightarrow$ **5 passes scheduled for capture**.

### 3.3 Daily Capture Duration & Disk Space Arithmetic
- **Raw AOS-to-LOS Capture Time (5 passes):**
  $$T_{\text{raw}} = 948 + 926 + 902 + 924 + 905 = \mathbf{4,605\text{ seconds}}\ (76.75\text{ minutes})$$
- **Total Capture Time with Margins (`-60 s` pre-AOS, `+60 s` post-LOS = `+120 s/pass`):**
  $$T_{\text{total}} = 4,605 + (5 \times 120) = \mathbf{5,205\text{ seconds}}\ (86.75\text{ minutes})$$
- **Raw IQ Data Rate (`1.024 MS/s`, 16-bit signed complex I/Q `cs16` = 4 bytes/sample):**
  $$R_{\text{bytes}} = 1,024,000\text{ samples/s} \times 4\text{ bytes/sample} = \mathbf{4,096,000\text{ bytes/s}}\ (\approx 4.096\text{ MB/s})$$
- **Daily Raw IQ Storage:**
  - Without margins ($4,605\text{ s}$): $4,605 \times 4,096,000 = 18,862,080,000\text{ bytes} \approx \mathbf{18.86\text{ GB}}\ (17.57\text{ GiB})$.
  - With $\pm 60\text{ s}$ margins ($5,205\text{ s}$): $5,205 \times 4,096,000 = 21,319,680,000\text{ bytes} \approx \mathbf{21.32\text{ GB}}\ (19.86\text{ GiB})$.
  - *(Comparison: At `2.4 MS/s` (`9.6 MB/s`), $5,205\text{ s}$ would require $\mathbf{49.97\text{ GB/day}}$).*
- **Retention & Disk Budget:** With `235 GiB` available on `/dev/nvme0n1p8`, retaining raw IQ files for **48 hours** requires $\sim 42.6\text{ GB}$ ($\sim 40\text{ GiB}$) steady-state; worst-case 7-day retention if every pass fails (`35 passes`) requires $7 \times 21.32\text{ GB} = \mathbf{149.24\text{ GB}}\ (\approx 139.0\text{ GiB})$, fitting within available space with `~96 GiB` headroom. Decoded PNG products and JSON sidecars require $< 15\text{ MB/pass}$ and are retained permanently.

### 3.4 Host Execution & Power Management
- **Target Machine:** Linux workstation/laptop running Ubuntu/Debian (`khanhtan`), plugged into continuous AC power during automated operations.
- **Preventing Sleep/Suspend:** Run the supervisor under `systemd-inhibit --what=sleep:idle --who="satops-pipeline" --why="Unattended satellite pass capture"` (and verify `HandleLidSwitch=ignore` in `/etc/systemd/logind.conf`, see `TODO #5`).

---

## 4. Architecture

The pipeline is decomposed into six standalone CLI stages connected strictly through atomic files on disk and UTC timestamps (a strict one-way DAG; no stage invokes an earlier stage).

### 4.1 Cross-Stage Logging, CLI & Exit-Code Standard
- **Log Format & Files:** All stages append structured UTC lines (`O_APPEND`) to `logs/pipeline.log` formatted as:
  `YYYY-MM-DDTHH:MM:SSZ [LEVEL] [STAGE] message` (e.g., `2026-11-13T03:43:50Z [INFO] [CAPTURE] Started recording NOAA-19`). Stage-specific files inside `passes/<pass_id>/` (`capture.log`, `decode.log`) store raw merged `stdout`/`stderr` from the underlying subprocesses.
- **Standard CLI Options:** Every stage accepts `--config <path>`, `--pass-dir <path>`, and `--now-utc <ISO8601>` (for deterministic timestamp injection). Additional stage-specific flags:
  - `plan.py --dry-run`
  - `trigger.py --min-free-gib <float>`
  - `capture.py --timeout-override <int> --capture-cmd-override <str>` (used by Test F4)
  - `check.py --standalone --expected-lines <int> --satellite <str>`
  - `store.py --standalone --satellite <str> --aos-utc <ISO8601> --outcome <str>`
- **Exit-Code Contract:** Stages `1`–`5` return exit code **`0`** upon completing their workflow normally — **including when a pass outcome is `SKIPPED` or `FAILED`** (since those are valid recorded outcomes in `sidecar.json`). Stages return exit code **`1`** only on unhandled exceptions, corrupt configuration files, or unrecoverable filesystem errors (including `storage_write_error` in `store.py`, after logging the fallback JSON record to `logs/pipeline.log`) so `systemd` (`Restart=always`) only restarts genuinely crashed processes.
- **Process Orchestration Model:** `supervisor.py` runs continuously under `systemd` (`Restart=always`), polling `state/schedule.json` every `supervisor_poll_interval_s` (`10 s`), invoking `plan.py` at startup and every `plan_refresh_hours` (`6 h`), and invoking `trigger.py` `pre_pass_lead_s` (`30 s`) before each `SCHEDULED` pass's `scheduled_start_utc`. When guards pass, `trigger.py` spawns `capture.py` via `subprocess.Popen` (recording the child `capture.py` PID into `state/sdr_lock.json` and `state/inflight_<pass_id>.json`). When `capture.py` finishes, it spawns a detached background chain (`start_new_session=True`, so supervisor restarts do not kill active decodes) executing `decode.py -> check.py -> store.py`. For trigger-aborted passes, `trigger.py` executes `check.py -> store.py` synchronously. **v1 implementation note:** the Session 23 code runs decode, check and store synchronously in the supervisor; see §0.

```text
[1. PLAN] ---> schedule.json ---> [2. TRIGGER] ---> sdr_lock.json + inflight_<pass_id>.json + pass_dir/sidecar.json
                                                                           |
[6. STORE] <--- sidecar.json <--- [5. CHECK] <--- products/ <--- [4. DECODE (async)] <--- raw.cs16 <--- [3. CAPTURE]
```

| Stage | Input Artifacts | Output Artifacts | Execution & Failure Behaviour |
| :--- | :--- | :--- | :--- |
| **1. PLAN**<br>(`plan.py`) | `config/config.json`, Celestrak per-NORAD TLE endpoint, cached `state/noaa.tle`, prior `state/schedule.json` | `state/schedule.json` (atomic `.tmp` + `os.replace()`), `state/noaa.tle` | **TLE Acquisition & Validation:** Fetches per-satellite TLEs via `config["tle"]["url_template"]` (formatted with each `norad_id` in `config["satellites"]`) using configured timeout/retries, validates 3-line blocks, NORAD IDs, and modulo-10 checksums, and writes the combined `state/noaa.tle` via atomic `.tmp` + `os.replace()`. Falls back to the cached entry in `state/noaa.tle` for any satellite whose fetch fails. If TLE data is missing/corrupt for all configured satellites, outputs `"passes": []` with `"plan_error": "tle_stale_or_unavailable"`.<br><br>**Prediction & Filtering:** Propagates `[now_utc, now_utc + 24h]` over `horizon_elevation_deg: 0.0` (WGS84 `altitude_m`), excluding passes already in progress (`aos_utc < now_utc`). Computes per-satellite TLE epoch age at `aos_utc`; tags passes with `tle_age_at_aos_hours > 72` as `SKIPPED` (`tle_stale_or_unavailable`), then `max_elevation_deg < 30.0` as `SKIPPED` (`below_min_elevation`).<br><br>**Overlap Resolution:** Sorts remaining passes by `(-max_elevation_deg, aos_utc, norad_id)` and greedily selects passes whose margined window `[aos - 60s, los + 60s]` maintains $\ge$ `min_inter_pass_gap_s` ($10\text{ s}$) from already-selected passes; conflicting passes are tagged `SKIPPED` (`overlap_lower_elevation`).<br><br>**Refresh & Folders:** On 6-hourly refresh, matches existing `norad_id` within $\pm 300\text{ s}$ of `aos_utc` to preserve original `pass_id` and terminal status. Does not create `passes/` folders for Stage 1 `SKIPPED` passes. Supports `--dry-run` (injects synthetic NOAA-19 pass at `now_utc + 120s`, $30\text{ s}$ duration, $45.0^\circ$ max El, bypassing TLE age check). |
| **2. TRIGGER**<br>(`trigger.py`) | `state/schedule.json`, system UTC clock, `state/inflight_*.json`, `state/sdr_lock.json` | `passes/<pass_id>/` directory, initial `sidecar.json`, `state/sdr_lock.json`, `state/inflight_<pass_id>.json` | **Crash Recovery & Idempotency:** On startup, scans `state/inflight_*.json` and `state/sdr_lock.json`; for any lock/state file whose `pid` is no longer alive (`os.kill(pid, 0)` raises `ProcessLookupError`), removes the stale files and marks that interrupted pass `FAILED` (`supervisor_restarted_mid_pass`) via `check.py -> store.py`. Skips any `SCHEDULED` pass in `schedule.json` for which `passes/<pass_id>/sidecar.json` already exists.<br><br>**Pre-Pass Guards & Dispatch:** Evaluates upcoming `SCHEDULED` passes `pre_pass_lead_s` (`30 s`) before `scheduled_start_utc`: checks `timedatectl show -p NTPSynchronized --value` (`host_clock_unsynced`), post-`scheduled_stop_utc` wake (`missed_pass_window`), available disk space via `os.statvfs(base_dir)` (`f_bavail * f_frsize >= 2 * expected_iq_bytes + min_free_safety_gib * 1024^3`, overridable via `--min-free-gib`, invoking `store.py --prune-only` first if low; `insufficient_disk_space`), and RTL-SDR availability plus exclusive lock acquisition on `state/sdr_lock.json` (`{"pass_id", "pid", "acquired_utc"}` under `fcntl.flock(state/sdr.lock)`; `dongle_unavailable`). Creates `passes/<pass_id>/` and writes initial `sidecar.json` (initializing all keys, including `null` defaults). If a guard failed, sets `trigger_abort_reason` and runs `check.py -> store.py` synchronously; otherwise spawns `capture.py` via `subprocess.Popen` and writes the child PID to `state/sdr_lock.json` and `state/inflight_<pass_id>.json` (`{"pass_id", "pid", "stage", "started_utc", "pass_dir"}`). |
| **3. CAPTURE**<br>(`capture.py`) | `sidecar.json` (`frequency_hz`, `sample_rate_hz`, `baseband_format`, `gain_db`, `scheduled_start_utc`, `scheduled_stop_utc`, `scheduled_duration_s`), RTL-SDR dongle | `raw_baseband_tmp.cs16` $\rightarrow$ `raw_baseband.cs16`, `capture.log`, updated `sidecar.json` | **Window & Process Lifecycle:** Invoked at `scheduled_start_utc`. If invoked late (`scheduled_start_utc < now_utc < scheduled_stop_utc`), truncates effective duration to `scheduled_stop_utc - now_utc` so it never overruns `scheduled_stop_utc`; if `now_utc >= scheduled_stop_utc`, aborts immediately with `capture_abort_reason = "missed_pass_window"`. Launches `satdump record` passing the extension-less prefix `passes/<pass_id>/raw_baseband_tmp` (so SatDump writes `raw_baseband_tmp.cs16`; overridable via `--capture-cmd-override`) via `subprocess.Popen` with wall-clock deadline `effective_duration_s + 30 s` (`--timeout-override` if supplied). If deadline expires, sends `SIGTERM`, waits $5\text{ s}$, then sends `SIGKILL` and sets `capture_abort_reason = "capture_timeout"`. If subprocess exits non-zero before normal stop, sets `capture_abort_reason = "capture_runtime_error"`.<br><br>**Release, Promotion & Worker Spawn:** Stamps `actual_stop_utc` after process reap and file `os.fsync()`, **deletes `state/sdr_lock.json` immediately before decoding starts**, and promotes `raw_baseband_tmp.cs16` $\rightarrow$ `raw_baseband.cs16` via `os.replace()` even on truncated captures so Stage 6 can prune it. Records `recorded_duration_s` and verifies `iq_file_bytes >= 0.50 * expected_iq_bytes`; if smaller or $0\text{ bytes}$ (and no prior abort), sets `capture_abort_reason = "capture_incomplete"`. Spawns a detached background worker (`start_new_session=True`) executing `decode.py -> check.py -> store.py`. |
| **4. DECODE**<br>(`decode.py`) | `raw_baseband.cs16`, `sidecar.json` (`satellite`, `sample_rate_hz`, `baseband_format`, `trigger_abort_reason`, `capture_abort_reason`) | `products/` (`meteor_m2-x_lrpt.cadu`, `MSU-MR/`, `dataset.json`), `decode.log`, updated `sidecar.json` | **Skip & Concurrency Control:** If `trigger_abort_reason` or `capture_abort_reason` is set, or `raw_baseband.cs16` is missing / 0 bytes, skips SatDump and hands off to Stage 5. Otherwise acquires `fcntl.flock(state/decode.lock)`, records `decode_started_utc`, and runs `satdump <pipeline_id from config> baseband <cs16> products/ --samplerate <sr> --baseband_format cs16` bounded by `decode_timeout_s` (`300 s`, `SIGTERM` -> `5 s` -> `SIGKILL`). Records `decode_ended_utc`, the command and the SatDump version banner, and sets `decode_abort_reason = "decoder_error"` on timeout, non-zero exit, or an empty `products/` folder. (v1: runs synchronously, see §0.) |
| **5. CHECK**<br>(`check.py`) | `products/*.cadu`, `products/**/*.png`, `sidecar.json` (`*_abort_reason`, `actual_stop_utc`) | Updated `sidecar.json` (`outcome`, `outcome_reasons`, `checks.cadu_bytes`, `checks.cadu_frames_decoded`, `checks.png_count`, `raw_iq_kept`, `raw_iq_delete_after_utc`, `checked_at_utc`) | **Sticky failure rule:** if an earlier stage already set `SKIPPED`/`FAILED`, it is not re-evaluated. Otherwise counts decoded frames (`cadu_bytes // 1024`) and applies `classify_pass()` (§5.1). Retention: `+48 h` for `CAPTURED`, `+168 h` otherwise, anchored to `actual_stop_utc`. |
| **6. STORE**<br>(`store.py`) | Completed `sidecar.json`, `products/`, `raw_baseband.cs16` | Finalized `sidecar.json` (`stored_at_utc`), appended line in `catalogue.jsonl`, pruning of expired `.cs16` files | Acquires `fcntl.flock` on `state/catalogue.lock`. Checks idempotency (`stored_at_utc is None`); if not yet catalogued, appends one canonical sorted JSON line (§6.5) to `catalogue.jsonl` with `os.fsync()`, then atomically updates `stored_at_utc` in `sidecar.json` and deletes `state/inflight_<pass_id>.json`. Sweeps `passes/*/sidecar.json` globally to delete `.cs16` (and orphaned `raw_baseband_tmp.cs16`) files past `raw_iq_delete_after_utc`, updating `raw_iq_kept: false` and continuing on `PermissionError` (`iq_pruning_error` warning). Supports `--prune-only` (invoked by Stage 2 emergency cleanup) and `--standalone --satellite <str> --aos-utc <ISO8601> --outcome <str>`. |

## 5. Decisions D1-D8
| ID | Decision | Chosen Option | One-Sentence Reason | What Would Make Me Change It | Rejected Options & Why |
| --- | --- | --- | --- | --- | --- |
| **D1** | **Job Scheduling** | (a) Long-running Python supervisor loop managed by a `systemd` service (`Restart=always`), recomputing the pass schedule at startup and every 6 hours. | A single supervisor loop centralizes overlap conflict logic and state recovery in one process while `systemd` guarantees automatic restart after a crash. | If the host machine must power off completely between passes to save battery, requiring RTC wakeups + `systemd` timers. | (b) Per-pass `cron` / `at` jobs: Rejected because coordinating overlapping passes and shared dongle locks across independent processes is error-prone. |
| **D2** | **Start & Stop Margins** | Start `60 s` before predicted AOS and stop `60 s` after predicted LOS (configurable in `config.json`). | A 60-second buffer absorbs TLE propagation drift and USB SDR initialization latency without losing the top or bottom horizon lines of the pass. | If TLE age regularly exceeds 48 hours and causes $>60\text{ s}$ AOS shifts, or if consecutive passes require shrinking margins to 30 s. | 0 s margin: Rejected because USB initialization takes several seconds and minor TLE errors clip the start of passes. 180 s margin: Rejected because it causes unnecessary overlap on back-to-back passes (e.g. the 183 s gap at 14:57 UTC). |
| **D3** | **Pass Selection & Overlap Rule** | Minimum $\text{Max El} \ge 30.0^\circ$; on overlap, capture the higher-elevation pass and mark the lower one `SKIPPED` (`reason: overlap_lower_elevation`). | Passes above $30^\circ$ provide reliable link margin on our V-dipole (`PIPELINE.md` §3), and prioritizing higher elevation maximizes signal-to-noise ratio on a single-dongle setup. | If an operational priority rule is added requiring a specific satellite (e.g. emergency/priority spacecraft) to override elevation. | Lower threshold ($10^\circ$): Rejected because low-elevation passes produce noisy, partial images while consuming 15–20 GB/day of extra disk. |
| **D4** | **Live Decode vs. Record First** | (b) Record raw IQ (`cs16`) during pass, decode offline immediately after LOS, and delete raw IQ after 48 hours (unless outcome is `FAILED`/`DEGRADED`, kept 168 hours). | Recording raw baseband first decouples real-time USB I/O from CPU decoding and allows failed decodes to be replayed and debugged without losing the satellite pass. | If host disk space drops below 50 GiB total capacity, forcing live decoding without baseband retention. | (a) Live decode only: Rejected because any decoder bug or wrong satellite ID permanently destroys the pass data. |
| **D5** | **Capture & Decode Invocation** | **Invoke SatDump CLI directly from Python (`subprocess.Popen` with `SIGTERM`/`SIGKILL` control for Stage 3 capture and Stage 4 async offline decode)** using verified commands from `pipeline-design/satdump_evidence.txt` (`satdump record <out_no_ext> --source rtlsdr --samplerate 1.024e6 --frequency <HZ> --gain 35 --baseband_format cs16 --timeout <SEC>` for Stage 3; `satdump noaa_apt baseband ... --samplerate 1.024e6 --baseband_format cs16` for Stage 4). | Calling the verified SatDump `record` and `noaa_apt baseband` CLIs directly records native 4-byte `cs16` baseband without GUI fragility. | SatDump record and noaa_apt baseband CLIs directly records native 4-byte cs16 baseband without GUI fragility. | If USB sample drops occur under `satdump record`, requiring a different recorder and an explicit update to `config.json` and `expected_iq_bytes` math before running Stage 3 (no silent `.cu8` fallback in v1). | *GUI automation (`xdotool` / clicking `satdump-ui`)*: Rejected because GUI automation breaks silently when windows lose focus or run headless. *Silent `.cu8` fallback*: Rejected because 2-byte samples break the 4-byte `cs16` byte-count gates. |
| **D6** | **Naming & Atomic Storage** | **One folder per pass named** `<SATELLITE>_<YYYYMMDDTHHMMSSZ>` (e.g. `NOAA-19_20261113T034450Z/`), a `sidecar.json` per pass, and a central `catalogue.jsonl`, all written via `.tmp` + atomic `os.replace()`. | UTC ISO-8601 folder names sort chronologically without timezone collisions, and atomic rename prevents half-written files from appearing valid after a crash. | If pass volume grows to thousands of passes requiring nested `YYYY/MM/` subdirectories or SQLite indexing. | *Local timezone naming (`+0700`)*: Rejected because local timestamps create sorting and daylight/offset ambiguity. |
| **D7** | **Good Capture Criteria** | **Decoded LRPT frame count:** `cadu_frames_decoded = cadu_bytes // 1024` must be `>= min_cadu_frames` (`100`, **placeholder**). | LRPT is digital with forward error correction: noise cannot produce frames that pass Viterbi and the deframer sync, so noise gives 0 (`satdump_evidence.txt` §8.4: 120 s noise -> 0 bytes). This replaces the APT pixel-spread checks, which could not separate noise (45.73) from the 'real' NOAA pass (45.50). | When a known-good LRPT pass exists: set `min_cadu_frames` from its frame count, and define a DEGRADED band for partial lock. | *Pixel spread / image size*: removed, see §0. *Exit code only*: rejected, SatDump exits 0 on noise. |
| **D8** | **Failure Notification & Visibility** | **Structured UTC log files (`pipeline.log` + per-pass logs) plus one automated end-of-day UTC summary report** (`daily_summary_YYYYMMDD.txt` written to disk.) | Combining granular UTC logs with a concise daily summary prevents silent failures while avoiding alert fatigue during normal operation. | If the pipeline is deployed to a remote unattended site without daily manual log checks, requiring webhook/email alerts on `FAILED` passes. | *Log files only*: Rejected because multi-megabyte logs make missed passes easy to overlook. *Alert on every event*: Rejected due to notification spam. |

*Stretch Improvement (Future Version — Not in v1)*: NOAA-19 (`137.1000 MHz`), NOAA-15 (`137.6200 MHz`), and NOAA-18 (`137.9125 MHz`) span `0.8125 MHz` of spectrum, fitting inside a single `1.024 MS/s` or `2.4 MS/s` wideband IQ recording. In a future version, overlapping passes could be captured in one wideband baseband file and decoded twice offline with frequency-shift offsets.

### 5.1 Outcome Decision Function & Exhaustive Table

Stage 5 (`check.py`) evaluates outcomes using strict top-down precedence so every input combination maps to exactly one outcome and primary reason code from §7.1:

```python
def classify_pass(trigger_abort, capture_abort, decode_abort, cadu_frames, min_frames):
    # Mirrors satops-pipeline/check.py (Session 23). Early aborts are never promoted.
    if trigger_abort:
        if trigger_abort in ("supervisor_restarted_mid_pass", "missed_pass_window"):
            return "FAILED", trigger_abort
        return "SKIPPED", trigger_abort
    if capture_abort:
        return "FAILED", capture_abort
    if decode_abort:
        return "FAILED", decode_abort
    if cadu_frames < min_frames:          # min_cadu_frames = 100 (placeholder)
        return "FAILED", "no_signal_lock_or_flat_image"
    return "CAPTURED", None
```

| --- | --- | --- | --- |
| 1 | Pre-AOS guard failed (`trigger_abort_reason` set in `sidecar.json` by `trigger.py`, excluding `missed_pass_window`) | **`SKIPPED`** | `dongle_unavailable` / `host_clock_unsynced` / `insufficient_disk_space` |
| 2 | Runtime abort (`trigger_abort_reason == "missed_pass_window"` or `capture_abort_reason` set in `sidecar.json`) | **`FAILED`** | `missed_pass_window` / `capture_timeout` / `capture_incomplete` / `capture_runtime_error` / `supervisor_restarted_mid_pass` |
| 3 | Decoder failure (`decode_abort_reason` set: timeout, non-zero exit, or empty `products/`) | **`FAILED`** | `decoder_error` |
| 4 | Decoder ran, `cadu_frames_decoded < min_cadu_frames` (noise, wrong frequency/mode, or too little signal) | **`FAILED`** | `no_signal_lock_or_flat_image` |
| 5 | Decoder ran, `cadu_frames_decoded >= min_cadu_frames` | **`CAPTURED`** | `[]` *(none)* |

## 6. Data Layout and Sidecar Fields

### 6.1 Directory Tree

```text
satops-pipeline/
├── config/
│   └── config.json                         # Station coordinates, TLE URL, paths, frequencies, margins, thresholds
├── state/
│   ├── noaa.tle                            # Cached Celestrak NOAA TLE file
│   ├── schedule.json                       # Current 24h pass schedule (SCHEDULED & SKIPPED)
│   ├── sdr.lock                            # fcntl.flock mutex serializing acquisition/release of sdr_lock.json
│   ├── sdr_lock.json                       # Hardware SDR lock state (written by Stage 2, deleted by Stage 3 at actual_stop_utc)
│   ├── decode.lock                         # fcntl.flock mutex capping concurrent offline decodes (max_concurrent_decodes: 1)
│   ├── inflight_<pass_id>.json             # Per-pass crash-recovery state (written by Stage 2, deleted by Stage 6)
│   └── catalogue.lock                      # fcntl.flock mutex serializing appends to catalogue.jsonl
├── logs/
│   ├── pipeline.log                        # Main supervisor & stage UTC log
│   ├── fault_tests.log                     # Committed raw output of fault-injection tests F1–F6
│   └── daily_summary_YYYYMMDD.txt          # End-of-day pass outcome digest
├── passes/
│   └── NOAA-19_20261113T034450Z/           # One folder per attempted pass (or post-trigger SKIPPED pass)
│       ├── raw_baseband.cs16               # Raw 16-bit IQ (pruned after 48h if CAPTURED, 168h if FAILED/DEGRADED)
│       ├── capture.log                     # Raw merged stdout/stderr from satdump record
│       ├── decode.log                      # Raw merged stdout/stderr from satdump noaa_apt baseband
│       ├── sidecar.json                    # Machine-readable pass metadata & check results
│       ├── .sidecar.lock                   # fcntl.flock per-pass mutex serializing atomic read-merge-write updates
│       └── products/                       # SatDump LRPT output: meteor_m2-x_lrpt.cadu, MSU-MR/, dataset.json
└── catalogue.jsonl                         # Append-only JSON-Lines master index of all passes
```

### 6.2 Per-Pass Metadata (`sidecar.json`) Schema & Concurrency Rules
- **Field Ownership, Per-Pass Locking & Concurrent Read–Merge–Write Rule:** Because Stage 4 (`decode.py`), Stage 5 (`check.py`), and Stage 6 (`store.py` global retention sweep) run asynchronously in the background while Stage 2/3 may already be executing a subsequent pass, every stage owns a disjoint subset of keys and updates `sidecar.json` while holding an exclusive `fcntl.flock` on `passes/<pass_id>/.sidecar.lock`. Inside the lock, the writer re-reads the latest `sidecar.json` from disk, merges only its owned top-level keys (performing a **1-level deep merge** on the nested `checks` dictionary so sibling subkeys are never overwritten), writes to `sidecar.json.tmp`, calls `os.fsync()`, and atomically renames via `os.replace()`.
  - *Stage 2 (`TRIGGER`) owns:* `schema_version`, pass identity/schedule fields, SDR parameters copied from `config["sdr"]` (`sample_rate_hz`, `baseband_format`, `gain_db`), `tle_*`, `host_clock_synced`, `free_disk_bytes_pre`, `pipeline_git_commit` (falls back to `"nogit"` outside a Git repository), `trigger_abort_reason`, and initializes all remaining top-level and `checks.*` subkeys to `null` (populating `checks.expected_iq_bytes`).
  - *Stage 3 (`CAPTURE`) owns:* `actual_start_utc`, `actual_stop_utc`, `recorded_duration_s`, `capture_command`, `checks.iq_file_bytes`, and `capture_abort_reason`.
  - *Stage 4 (`DECODE`) owns:* `decode_command`, `tool_version`, `decode_started_utc`, `decode_ended_utc`, and `decode_abort_reason`.
  - *Stage 6 (`STORE`) owns:* `stored_at_utc`, and updates `raw_iq_kept: false` after pruning expired `.cs16` files.
- **Null Convention for `SKIPPED` / Early-`FAILED` Passes:** Fields belonging to stages that did not execute are explicitly set to `null` rather than omitted, ensuring stable JSON keys across all outcomes.

```json
{
  "schema_version": "1.0",
  "pass_id": "NOAA-19_20261113T034450Z",
  "satellite": "NOAA-19",
  "norad_id": 33591,
  "frequency_hz": 137100000,
  "sample_rate_hz": 1024000,
  "baseband_format": "cs16",
  "gain_db": 35.0,
  "aos_utc": "2026-11-13T03:44:50Z",
  "tca_utc": "2026-11-13T03:52:44Z",
  "los_utc": "2026-11-13T04:00:38Z",
  "aos_duration_s": 948,
  "max_elevation_deg": 88.31,
  "scheduled_start_utc": "2026-11-13T03:43:50Z",
  "scheduled_stop_utc": "2026-11-13T04:01:38Z",
  "scheduled_duration_s": 1068,
  "actual_start_utc": "2026-11-13T03:43:51Z",
  "actual_stop_utc": "2026-11-13T04:01:38Z",
  "recorded_duration_s": 1067,
  "decode_started_utc": "2026-11-13T04:01:39Z",
  "decode_ended_utc": "2026-11-13T04:02:11Z",
  "checked_at_utc": "2026-11-13T04:02:12Z",
  "stored_at_utc": "2026-11-13T04:02:12Z",
  "tle_epoch_utc": "2026-11-12T18:14:22Z",
  "tle_age_at_aos_hours": 9.5,
  "host_clock_synced": true,
  "free_disk_bytes_pre": 252329328640,
  "capture_command": "satdump record passes/NOAA-19_20261113T034450Z/raw_baseband --source rtlsdr --samplerate 1.024e6 --frequency 137100000 --gain 35.0 --baseband_format cs16 --timeout 1068",
  "decode_command": "satdump noaa_apt baseband passes/NOAA-19_20261113T034450Z/raw_baseband.cs16 passes/NOAA-19_20261113T034450Z/products --samplerate 1.024e6 --baseband_format cs16",
  "tool_version": "TODO_SATDUMP_VERSION",
  "pipeline_git_commit": "27cd162",
  "trigger_abort_reason": null,
  "capture_abort_reason": null,
  "decode_abort_reason": null,
  "outcome": "CAPTURED",
  "outcome_reasons": [],
  "checks": {
    "iq_file_bytes": 4374528000,
    "expected_iq_bytes": 4374528000,
    "dataset_satellite": "NOAA-19",
    "dataset_satellite_generic": false,
    "dataset_timestamp": 1794541490.0,
    "dataset_timestamp_fallback": false,
    "dataset_timestamp_valid": true,
    "dataset_satellite_match": true
  },
  "raw_iq_path": "passes/NOAA-19_20261113T034450Z/raw_baseband.cs16",
  "raw_iq_kept": true,
  "raw_iq_delete_after_utc": "2026-11-15T04:01:38Z"
}
```

### 6.3 Configuration File (`config/config.json`) Schema
Python dependencies required by the pipeline (`requirements.txt`): `skyfield` (or `ephem`, see `TODO #3`), `Pillow`, and `numpy`.

```json
{
  "paths": {
    "base_dir": ".",
    "state_dir": "state",
    "passes_dir": "passes",
    "logs_dir": "logs",
    "catalogue_file": "catalogue.jsonl"
  },
  "station": {
    "name": "Hanoi",
    "latitude_deg": 21.03,
    "longitude_deg": 105.85,
    "altitude_m": 15.0
  },
  "tle": {
    "url_template": "https://celestrak.org/NORAD/elements/gp.php?CATNR={norad_id}&FORMAT=tle",
    "timeout_s": 15,
    "retry_count": 2,
    "user_agent": "satops-pipeline/1.0"
  },
  "scheduling": {
    "horizon_elevation_deg": 0.0,
    "min_max_elevation_deg": 30.0,
    "pre_aos_margin_s": 60,
    "post_los_margin_s": 60,
    "min_inter_pass_gap_s": 10,
    "tle_max_age_hours": 72,
    "plan_refresh_hours": 6,
    "supervisor_poll_interval_s": 10,
    "pre_pass_lead_s": 30
  },
  "execution": {
    "decode_timeout_s": 300,
    "max_concurrent_decodes": 1
  },
  "sdr": {
    "sample_rate_hz": 1024000,
    "baseband_format": "cs16",
    "gain_db": 35.0,
    "agc": false,
    "bias_tee": false
  },
  "satellites": [
    { "name": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000, "pipeline_id": "meteor_m2-x_lrpt" },
    { "name": "METEOR-M2 4", "norad_id": 59051, "frequency_hz": 137900000, "pipeline_id": "meteor_m2-x_lrpt" }
  ],
  "quality": {
    "min_cadu_frames": 100
  },
  "storage": {
    "min_free_safety_gib": 10.0,
    "keep_captured_iq_hours": 48,
    "keep_failed_iq_hours": 168
  }
}
```

### 6.4 Schedule File (`state/schedule.json`) Schema
Written atomically by Stage 1 (`plan.py`) and read by Stage 2 (`trigger.py`). Contains a top-level envelope and a `passes` array sorted by `aos_utc`:

```json
{
  {
  "schema_version": "1.0",
  "generated_at_utc": "2026-11-13T02:06:00Z",
  "horizon_start_utc": "2026-11-13T02:06:00Z",
  "horizon_end_utc": "2026-11-14T02:06:00Z",
  "tle_source_url": "[https://celestrak.org/NORAD/elements/gp.php?CATNR=){norad_id}&FORMAT=tle]",
  "tle_fetch_status": "OK",
  "passes": [
      {
        "pass_id": "NOAA-19_20261113T034450Z",
        "satellite": "NOAA-19",
        "norad_id": 33591,
        "frequency_hz": 137100000,
        "aos_utc": "2026-11-13T03:44:50Z",
        "tca_utc": "2026-11-13T03:52:44Z",
        "los_utc": "2026-11-13T04:00:38Z",
        "aos_duration_s": 948,
        "scheduled_start_utc": "2026-11-13T03:43:50Z",
        "scheduled_stop_utc": "2026-11-13T04:01:38Z",
        "scheduled_duration_s": 1068,
        "expected_iq_bytes": 4374528000,
        "max_elevation_deg": 88.31,
        "tle_epoch_utc": "2026-11-12T18:14:22Z",
        "tle_age_at_aos_hours": 9.5,
        "status": "SCHEDULED",
        "reasons": []
      }
    ]
  }
}
```

### 6.5 Master Catalogue (`catalogue.jsonl`) Schema
Appended atomically under `fcntl.flock(state/catalogue.lock)` by Stage 6 (`store.py`) using compact sorted JSON (`json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"`). Duplicate `pass_id` entries are skipped if `sidecar.json["stored_at_utc"]` is already non-null:

```json
{
  "aos_utc": "2026-11-13T03:44:50Z",
  "checks": {
    "iq_file_bytes": 4374528000,
  },
  "los_utc": "2026-11-13T04:00:38Z",
  "max_elevation_deg": 88.31,
  "norad_id": 33591,
  "outcome": "CAPTURED",
  "outcome_reasons": [],
  "pass_id": "NOAA-19_20261113T034450Z",
  "satellite": "NOAA-19",
  "schema_version": "1.0",
  "sidecar_path": "passes/NOAA-19_20261113T034450Z/sidecar.json",
  "stored_at_utc":"2026-11-13T04:02:12Z"
}
```

## 7. Failure Table

### 7.1 Controlled Reason-Code Vocabulary
All stages, tables, `sidecar.json` records, and `catalogue.jsonl` entries must emit reason strings strictly from this controlled list:

| Reason Code | Valid Outcome(s) | Trigger Condition |
| :--- | :---: | :--- |
| `below_min_elevation` | `SKIPPED` | Predicted `max_elevation_deg < 30.0°`. |
| `overlap_lower_elevation` | `SKIPPED` | Pass overlaps another scheduled pass with higher `max_elevation_deg` (or violates `min_inter_pass_gap_s`). |
| `dongle_unavailable` | `SKIPPED` | RTL-SDR not detected, `state/sdr_lock.json` active, or busy (`usb_claim_interface` error) at pre-pass check. |
| `tle_stale_or_unavailable` | `SKIPPED` | TLE download failed and cached TLE age `aos_utc > 72 hours` (or missing). |
| `host_clock_unsynced` | `SKIPPED` | `timedatectl` reports `System clock synchronized: no` prior to AOS. |
| `missed_pass_window` | `FAILED` | Host woke from sleep or started after predicted `LOS` (or `scheduled_stop_utc`) of a scheduled pass. |
| `insufficient_disk_space` | `SKIPPED` | Free disk space `< (2 * expected_iq_bytes + min_free_safety_gib * 1024^3)` after pruning expired IQ. |
| `capture_timeout` | `FAILED` | Capture subprocess exceeded `scheduled_duration + 30 s` hard timeout. |
| `capture_incomplete` | `FAILED` | Recorded `.cs16` file is 0 bytes or `< 50%` of `expected_iq_bytes`. |
| `capture_runtime_error` | `FAILED` | Capture subprocess exited non-zero mid-pass (USB disconnect, `ENOSPC`, or hardware reset). |
| `supervisor_restarted_mid_pass` | `FAILED` | Orphaned `state/inflight_<pass_id>.json` with dead PID found on supervisor startup. |
| `decoder_error` | `FAILED` | `satdump` timed out, exited non-zero, or wrote nothing into `products/`. |
| `no_signal_lock_or_flat_image` | `FAILED` | Decoder finished but `cadu_frames_decoded < min_cadu_frames`. (Name kept from the APT design so earlier records stay comparable; for LRPT it means 'no frames'.) |
| `plan_error` | *(log only)* | `plan.py` raised; the supervisor logs it and keeps the previous `schedule.json`. |
| `storage_write_error` | `FAILED` | Atomic `.tmp` write or `catalogue.jsonl` append failed due to disk I/O error. |
| `iq_pruning_error` | *(Warning only)* | Deleting expired `.cs16` file failed; logged to `pipeline.log` without altering pass outcome. |

### 7.2 Failure Modes and Recovery Table

| # | Failure Mode | Stage | How It Is Detected | What the Pipeline Does | Resulting Outcome |
| --- | --- | --- | --- | --- | --- |
| **1** | **RTL-SDR Dongle Not Found or Claimed by DVB Driver (`usb_claim_interface error`)** | `2 (TRIGGER)` | Pre-pass probe (`rtl_test -t` or SDR device enumeration) exits non-zero or reports 0 devices. | Logs exact stderr from probe; aborts capture without starting recorder; writes sidecar and archives via Stages 5–6. | **`SKIPPED`** (`dongle_unavailable`) |
| **2** | **TLE Download Failed or TLE Too Old** | `1 (PLAN)` | Network fetch fails and cached `noaa.tle` epoch age at `aos_utc` exceeds `72 hours`. | Logs fetch error and TLE age; refuses to schedule captures on stale orbital predictions; retries fetch next cycle. | **`SKIPPED`** (`tle_stale_or_unavailable`) |
| **3** | **Machine Asleep or System Clock Unsynchronized** | `2 (TRIGGER)` | `timedatectl status` reports `System clock synchronized: no`, or supervisor wake timestamp is already past `LOS`. | Logs clock sync status / missed pass window; writes retrospective sidecar for missed pass; does not attempt partial capture after LOS. | **`SKIPPED`** (`host_clock_unsynced`) or **`FAILED`** (`missed_pass_window`) |
| **4** | **Capture Process Hangs Past Scheduled Stop** | `3 (CAPTURE)` | `subprocess.Popen` monitor detects wall-clock elapsed time `> effective_duration_s + 30 s`. | Sends `SIGTERM`, waits `5 s`, then sends `SIGKILL`, releases `state/sdr_lock.json`, and sets `capture_abort_reason = "capture_timeout"`. | **`FAILED`** (`capture_timeout`) |
| **5** | **Disk Space Below Safety Threshold** | `2 (TRIGGER)` | `shutil.disk_usage()` shows free space `< (2 * expected_iq_bytes + min_free_safety_gib * 1024^3`. | Triggers immediate emergency cleanup of expired IQ files; re-checks disk; if still insufficient, aborts capture cleanly. | **`SKIPPED`** (`insufficient_disk_space`) |
| **6** | **Pipeline Crashed / Restarted Mid-Pass** | `2 (TRIGGER)` | On supervisor startup, orphaned `state/inflight_<pass_id>.json` with dead PID exists on disk. | Reads orphaned state file, marks that interrupted pass `FAILED` via Stages 5–6, deletes orphan lock/state files, and resumes schedule. | **`FAILED`** (`supervisor_restarted_mid_pass`) |
| **7** | **Wrong Frequency / Mode, Off-Pass Noise or Too Little Signal** | `5 (CHECK)` | Decoder finishes but writes a 0-byte (or below-threshold) `.cadu` (`satdump_evidence.txt` §8.4; real passes 1 and 2 on 2026-11-19). | Marks `FAILED`, keeps `.cs16` for 168 h so the pass can be re-decoded with the other mode or examined offline. | **`FAILED`** (`no_signal_lock_or_flat_image`) |
| **8** | ~~Wrong Satellite ID in Decoded Metadata~~ | - | **Removed in §0.** The LRPT check does not use `dataset.json` satellite metadata, so v1 has no `satellite_id_mismatch` outcome. | - | - |
| **9** | **USB Sample Drops** | `3 (CAPTURE)` | **Not detected in v1** beyond a 0-byte file (`capture_incomplete`). A short-but-nonzero file is not compared with the expected size. | Logged as a gap; sample-completeness check planned for Session 24. | *(not detected in v1)* |
| **11** | **Post-Pass Storage / Catalogue Write Corruption** | `6 (STORE)` | Disk I/O error or JSON serialization failure while writing `sidecar.json` or appending `catalogue.jsonl`. | Writes to `.tmp` first so existing `catalogue.jsonl` is never truncated; logs full JSON record to `logs/pipeline.log` as fallback recovery source and exits `1`. | **`FAILED`** (`storage_write_error`) |
| **12** | **Expired IQ Retention Pruning Failure** | 6 (`STORE`) | `os.remove()` raises `PermissionError` or `OSError` when deleting `.cs16` files past `raw_iq_delete_after_utc`. | Logs `ERROR` with exact file path in `logs/pipeline.log`, continues sweeping remaining files, and sets `disk_cleanup_warning: true` in `daily_summary_YYYYMMDD.txt`. | **`CAPTURED` / `DEGRADED`** *(unchanged; emits `iq_pruning_error` warning)* |

## 8. Test Plan and Acceptance Criteria

### 8.1 Offline & Fault-Injection Test Suite (No Satellite Required)

1. **Stage Independence:** Every stage (`plan.py`, `trigger.py`, `capture.py`, `decode.py`, `check.py`, `store.py`) accepts explicit CLI paths (`--config`, `--pass-dir`, `--now-utc`) so each can run standalone.
2. **Dry-Run Mode (`--dry-run --now-utc <ISO8601>`):** `plan.py` injects a synthetic `NOAA-19` pass (`norad_id: 33591`, `max_elevation_deg: 45.0°`, starting at `now_utc + 120s`, `30 s` AOS–LOS duration, bypassing the TLE age check), exercising planning, trigger guards, mock capture, and catalogue storage in `< 3 minutes`.
4. **Mandatory Fault-Injection Tests (Logged to `logs/fault_tests.log`):**
   - *Test F1 (No Dongle):* Run `trigger.py` with RTL-SDR unplugged $\rightarrow$ must exit (`0`) and record `SKIPPED` (`dongle_unavailable`).
   - *Test F2 (Stale TLE):* Run `plan.py` with a 5-day-old `state/noaa.tle` and network disabled $\rightarrow$ must exit `0` and tag passes `SKIPPED` (`tle_stale_or_unavailable`).
   - *Test F3 (Low Disk):* Run `trigger.py --min-free-gib 500` (exceeding `235 GiB` available) $\rightarrow$ must exit `0` and refuse capture with `SKIPPED` (`insufficient_disk_space`).
   - *Test F4 (Capture Hang):* Run `capture.py --pass-dir <dir> --timeout-override 5 --capture-cmd-override "sleep 60"` $\rightarrow$ `capture.py` must send `SIGTERM`/`SIGKILL` after 5 s, delete `state/sdr_lock.json`, set `capture_abort_reason = "capture_timeout"`, exit `0`, and record `FAILED` (`capture_timeout`) via Stages 5–6.
   - *Test F5 (Mid-Pass Crash Recovery):* Place an orphaned `state/inflight_NOAA-19_20261113T034450Z.json` on disk (`{"pass_id": "NOAA-19_20261113T034450Z", "pid": 99999, "stage": "CAPTURE", "started_utc": "2026-11-13T03:43:50Z", "pass_dir": "passes/NOAA-19_20261113T034450Z"}`) and start `trigger.py` / supervisor $\rightarrow$ must detect dead PID `99999`, clear the orphan lock/state files, and mark the interrupted pass `FAILED` (`supervisor_restarted_mid_pass`).
   - *Test F6 (Noise Check, LRPT):* Decode the 120 s off-pass RF noise `.cs16` with `meteor_m2-x_lrpt` and run `check.py` on it -> `meteor_m2-x_lrpt.cadu` is 0 bytes, `cadu_frames_decoded = 0`, outcome `FAILED` (`no_signal_lock_or_flat_image`), never `CAPTURED` (`logs/fault_tests.log`).

---

### 8.2 Session 24 Acceptance Criteria (Verifiable from Repository Files)
Session 24 passes if and only if all four criteria below are verified from committed files in `satops-internship`:
1. **Unattended Real Pass Proof:** One real NOAA-15, NOAA-18, or NOAA-19 pass ($\text{Max El} \ge 30.0^\circ$) selected autonomously by `plan.py` is captured, decoded, checked, and stored with **zero keyboard input** between supervisor start and catalogue commit, proven by continuous UTC timestamps in `logs/pipeline.log` and `sidecar.json`.
2. **Sidecar & Catalogue Completeness:** The completed pass directory contains `decode.log`, the SatDump `products/` folder (for a CAPTURED pass: a non-empty `meteor_m2-x_lrpt.cadu`), `sidecar.json` with all executed schema fields populated with real runtime values (no `TODO` strings; `null` permitted only on unexecuted stage fields for `SKIPPED`/`FAILED` passes), and a matching JSON line in `catalogue.jsonl`.
3. **Fault-Injection Log Proof:** All six fault-injection tests (`F1`–`F6`) are executed and their raw terminal outputs are committed in `logs/fault_tests.log`, each demonstrating the exact promised outcome (`SKIPPED` or `FAILED`) and reason code from §7.1 with zero false-green `CAPTURED` outcomes.
4. **Repository Hygiene:** No multi-gigabyte `.cs16` baseband files are committed to Git (verified via `.gitignore` and `git ls-files '*.cs16'`).

---

## 9. Build Order

To reach a working end-to-end chain as early as possible before polishing individual stages:

1. **Step 1 — Data Contracts & Skeleton** (`config.json` + `sidecar.json` / `schedule.json` / `catalogue.jsonl` schemas + `store.py`): Build atomic read–merge–write utilities, `fcntl.flock` catalogue appending, and retention pruning first so every subsequent stage has a standard output target.
3. **Step 3 — Offline Decode Stage** (`decode.py`): Wrap `satdump noaa_apt baseband ...` and verify end-to-end `decode -> check -> store`.
4. **Step 4 — Plan Stage** (`plan.py`): Implement TLE fetch/checksum validation, per-satellite epoch age checks, and greedy overlap resolution ($\text{Max El} \ge 30^\circ$).
5. **Step 5 — Trigger & Live Capture Stages** (`trigger.py` + `capture.py`): Implement pre-pass guards (`sdr_lock.json`, `inflight_<pass_id>.json`, disk, clock) and bounded `satdump record` capture, then run `--dry-run` end-to-end.
6. **Step 6 — Supervisor Loop & Daily Summary** (`supervisor.py`): Connect all six stages into the `systemd`-managed supervisor loop with end-of-day summary generation.

---

## 10. Open Questions & TODO Items

1. **`TODO` — Calibrate `min_cadu_frames`:** Placeholder `100`. Needs one known-good LRPT pass (frame count of a pass that produced a recognisable image). Until then no pass can be judged CAPTURED with confidence. (`satdump --version` still prints the usage banner; the version is taken from the decode log banner.)
2. **`TODO` — Concurrent Decode & Live Capture CPU/I/O Contention:** Because Stage 4 (`decode.py`) runs as an asynchronous background worker, decoding does not need to finish within the `63 s` gap between back-to-back passes (`NOAA-15` at `14:57:00 UTC` and `NOAA-19` at `15:00:03 UTC`). In Session 23, benchmark decode CPU/NVMe load by decoding Pass A concurrently while recording Pass B live via `satdump record` at `1.024 MS/s` (`4.096 MB/s`) to verify zero USB sample drops.
3. **`TODO` — Python Orbital Prediction Library (Resolved):** Verified Python 3.11 environment: `Pillow` and `numpy` were pre-installed, while `skyfield` (`skyfield-1.55` with `sgp4-2.27`) was installed and validated against Celestrak `CATNR` TLE queries. Pin `skyfield`, `Pillow`, and `numpy` in `requirements.txt` for Session 23 implementation.
4. **`TODO` — Host Laptop Lid/Power Policy:** Verify `/etc/systemd/logind.conf` settings (`HandleLidSwitch=ignore`) if running unattended captures with the laptop lid closed.
5. **`TODO` — Partial-lock DEGRADED rule (v2):** Replaces the APT noise-banding item. Define from real partial LRPT passes (frames above 0 but below a full pass).
---

## 9. Session 24 Unattended Acceptance Criteria & Hardening Rules (Written Pre-Run)

### 9.1 Unattended Run Acceptance Criteria (§2)
1. **Started by the system:** `supervisor.py` runs as a `systemd` service (`satops-pipeline.service`), starts automatically at boot, and restarts automatically after a crash (`Restart=on-failure`).
2. **Zero manual intervention:** From the recorded start timestamp until the recorded stop timestamp, no manual writes, restarts, config edits, or cable changes occur (any intervention invalidates the unattended window from that timestamp onward and must be logged in `INTERVENTIONS.md`).
3. **Duration & pass count:** Minimum **48 hours** continuous wall-clock runtime covering at least **3 scheduled passes** above the `30°` minimum elevation threshold, spanning at least one TLE refresh, one daily summary, and one retention evaluation.
4. **Complete pass accounting:** Every `SCHEDULED` pass in `state/schedule.json` whose window completes during the run produces **exactly one** line in `catalogue.jsonl` and **one** final `sidecar.json` outcome (`CAPTURED`, `DEGRADED`, `FAILED`, or `SKIPPED`) with explicit reason(s).
5. **Clean end state:** No stale `sdr.lock`, `supervisor.lock`, `inflight_*.json`, or `raw_baseband_tmp*` files remain; disk usage stays within budget; retention prunes expired raw `.cs16` files while preserving sidecars, logs, and catalogue entries.
6. **Known tagged code:** The entire run executes from a single tagged Git commit (`unattended-run-1`), and every `sidecar.json` records that exact commit hash in `code_version`.

### 9.2 Added Sample Completeness, Decode Coverage & Live Config Rules (§5.1, H10)
- **Sample completeness gate (`DEGRADED`):** `expected_bytes = sample_rate_hz * 4 * planned_duration_s`. `check.py` records `sample_completeness_ratio = raw_iq_bytes / expected_bytes`. If `ratio < 0.95` (`degraded_completeness_threshold_is_placeholder: true`), a pass that otherwise passes decoding is classified as **`DEGRADED`** with reason `incomplete_iq_capture` (and even if `cadu_frames == 0`, `incomplete_iq_capture` is appended to `outcome_reasons`).
- **Decode coverage gate (`decoder_incomplete`):** `decode.py` parses SatDump's last reported `Progress X%` and exit status (`returncode == 0` and `Demodulation finished` observed in `decode.log`). If the decoder exits abnormally or terminates early before reading the file, `check.py` refuses to classify the pass as `CAPTURED` or `no_signal_lock_or_flat_image`, recording `FAILED` with reason `decoder_incomplete`.
- **Live `config.json` behavior (H10):** `supervisor.py` re-reads `config.json` at the start of every scheduling/sleep iteration and before every pass execution without requiring a service restart; invalid JSON during an atomic-less manual edit is caught, logged, and falls back to the last valid in-memory config.
