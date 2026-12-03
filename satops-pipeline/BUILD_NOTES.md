# SatOps Pipeline — Session 23 Build & Verification Notes

> **Public export note:** Local run log files under `satops-pipeline/logs/*.log` are gitignored and omitted from the public repository export; exact pass/fail counts and command outcomes are summarized inline below.

## 1. Target Revision, Hardware & Architecture Summary
- **Target revision (2026-11-18):** NOAA-15, -18, and -19 APT transmitters ceased operation in 2025 (per NOAA OSPO; local APT captures on `2026-09-04` and `2026-11-17` produced only static, recorded in `pipeline-design/satdump_evidence.txt` §7). Target migrated to **METEOR-M2 3 (NORAD 57166)** and **METEOR-M2 4 (NORAD 59051)** LRPT downlinks (`137.900 MHz`, `72k` symbol rate, SatDump pipeline `meteor_m2-x_lrpt`).
- **3-way alive check (`2026-11-18/19` UTC, `pipeline-design/satdump_evidence.txt` §8):** Confirmed active on SatNOGS DB (`CGBSAT-VHF-JO32eu`: `2026-11-18 09:54:38Z` for M2-3; `2026-11-18 04:19:19Z` for M2-4) and verified local SatDump v1.2.2 pipeline parameters (`/usr/share/satdump/pipelines/Meteor-M.json` line 191: `cadu_size = 8192` bits = `1024` bytes/frame).
- **Hardware baseline vs. Session 23 real-pass hardware:** Designed for an `R820T2` RTL-SDR + horizontal V-dipole antenna (`~53–54 cm` legs, `120°` apex). On the Session 23 real passes, the dongle enumerated a `Fitipower FC0013` tuner and used the stock vertical telescopic whip antenna (`pipeline-design/PIPELINE_DESIGN.md` header).
- **6-stage architecture:** `plan.py` -> `trigger.py` -> `capture.py` -> `decode.py` -> `check.py` -> `store.py`, orchestrated by `supervisor.py` via atomic `.tmp` + `os.replace()` JSON writes, `fcntl.flock` locks, hard process timeouts, and `state/inflight_<pass_id>.json` crash recovery. In v1 (`ss23`), `supervisor.py` executes `capture -> decode -> check -> store` synchronously one pass at a time (`pipeline-design/PIPELINE_DESIGN.md` §0).

## 2. Per-Stage Build & Verification Summary

### 2.1 Unit & Regression Test Matrix (`pytest`)
Full test suite executed separately from `satops-pipeline/` (`logs/pytest_satops_pipeline.log`, `23 passed in 7.30s`) and from repository root (`logs/pytest_repo_root.log`, `23 passed in 7.29s`). After the round-3 decode change: `25 passed` from both folders (`logs/pytest_r3_satops_pipeline.log`, `logs/pytest_r3_repo_root.log`, Python 3.11 container):

| Stage / Module | Test File | Tests Covered | Quoted Raw Result |
| :--- | :--- | :--- | :--- |
| **1. PLAN** (`plan.py`) | `tests/test_step4_plan.py` | TLE modulo-10 checksum, stale TLE `SKIPPED`, overlap resolution keeping higher elevation | `3 passed` (`test_tle_checksum`, `test_stale_tle_gives_skipped`, `test_overlap_keeps_higher_elevation` `PASSED`) |
| **2. TRIGGER** (`trigger.py`) | `tests/test_step5_trigger_capture.py`, `tests/test_step7_review_r1.py` | Unsynced clock (`SKIPPED`), missing dongle (`SKIPPED`), low disk (`SKIPPED`), fail-closed when `timedatectl` fails | `4 passed` (`test_trigger_clock_unsynced`, `test_trigger_dongle_unavailable`, `test_trigger_insufficient_disk_space`, `test_clock_guard_fails_closed` `PASSED`) |
| **3. CAPTURE** (`capture.py`) | `tests/test_step5_trigger_capture.py`, `tests/test_step7_review_r1.py` | Capture timeout kills process & releases lock, non-zero exit (`capture_runtime_error`), empty file (`capture_incomplete`) | `3 passed` (`test_capture_timeout_releases_lock`, `test_capture_nonzero_exit_uses_vocabulary_code`, `test_capture_empty_file_uses_vocabulary_code` `PASSED`) |
| **4. DECODE** (`decode.py`) | `tests/test_step3_decode.py` | Skip on prior abort, missing `.cs16`, decode timeout, non-zero exit, exit 0 writing nothing | `5 passed` (`test_decode_skip_on_prior_abort` .. `test_decode_exit_zero_writes_nothing` `PASSED`) |
| **5. CHECK** (`check.py`) | `tests/test_step2_check.py` | Early aborts never promoted to `CAPTURED`, CADU byte/frame metrics (`cadu_bytes // 1024`) | `3 passed` (`test_early_aborts_never_promoted`, `test_frame_metrics`, `test_cadu_file_frame_count` `PASSED`) |
| **6. STORE** (`store.py`) | `tests/test_step1_store.py` | Half-written `.tmp` recovery, idempotent `catalogue.jsonl` append & IQ retention pruning | `2 passed` (`test_atomic_half_written`, `test_idempotent_catalogue_and_prune` `PASSED`) |
| **SUPERVISOR** (`supervisor.py`) | `tests/test_step6_supervisor.py`, `tests/test_step7_review_r1.py` | Orphaned `inflight_*.json` recovery, `SIGINT` lock release, skipping pass with existing `sidecar.json` after restart | `3 passed` (`test_recover_orphaned_inflight`, `test_sigint_mid_wait_releases_lock`, `test_already_started_pass_is_not_rerun` `PASSED`) |

### 2.2 Integration, Hardware & Fault-Injection Checks
- **Step 4 Orbital Cross-Check (`plan.py` vs. Gpredict, Hanoi `21.03° N, 105.85° E`):**
  - **TLE Epochs Used:** The two TLE sets used by `plan.py` on `2026-11-19` are archived in `satops-pipeline/evidence/tle_2026-11-19.txt`. The Gpredict side of the check (`pipeline-design/satdump_evidence.txt` §9) logged pass times and elevations without saving a screenshot or export of its TLE epoch.
    - `METEOR-M2 4` (`59051`): Epoch `26323.00538345` (`2026-11-19T00:07:45Z`), used by `plan.py` (`evidence/tle_2026-11-19.txt`); Gpredict epoch not recorded.
    - `METEOR-M2 3` (`57166`): Epoch `26322.95599767` (`2026-11-18T22:56:38Z`), used by `plan.py` (`evidence/tle_2026-11-19.txt`); Gpredict epoch not recorded.
  - **Pass Comparison:**
    - `METEOR-M2 4` (`2026-11-19T06:52:04Z`): AOS delta `0 s`, LOS delta `0 s`, Max El `37.88°` (`plan.py`) vs `37.89°` (Gpredict, `-0.01°`). *Why chosen below `40°`:* no Meteor-M2 3/4 pass exceeded `40°` during the daytime `2026-11-19` UTC window prior to `14:05Z`, so `37.88°` (above the `30.0°` config gate) was captured as the highest daytime pass while Pass #2 (`49.38°`) satisfied the `>= 40°` target.
    - `METEOR-M2 3` (`2026-11-19T14:05:21Z`): AOS delta `0 s`, LOS delta `0 s`, Max El `49.38°` (`plan.py`) vs `49.36°` (Gpredict, `+0.02°`).
- **30s Hardware Size Check (`1.024 MS/s`, `cs16`):** Expected `122,880,000` bytes; actual `121,507,840` bytes (`-1.12%`).
- **Dry-Run (`evidence/dry_run/`):** Full 6-stage dry run archived unmodified (`sidecar.json`, `catalogue.jsonl`, `pipeline.log`).
- **Fault-Injection Tests F1–F6 (`logs/fault_tests.log`, commit `9389d96`):** `11 passed in 7.27s` for automated fault tests F1–F5, plus real 120s off-pass RF noise decode (`F6_NOISE`) producing `cadu_bytes: 0`, `cadu_frames_decoded: 0`, `png_count: 0`, and `outcome: "FAILED"` (`no_signal_lock_or_flat_image`).

## 3. Attended Real Passes & RF Diagnosis
Two **attended real passes** were executed end-to-end by `supervisor.py --once` from `PLAN` through `STORE` with zero manual edits to `sidecar.json`, logs, or `catalogue.jsonl`:

| Pass | Satellite | Max El | Planned / Recorded IQ | CADU Frames | Outcome | Committed Evidence (`ss23`) |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| #1 (`06:52:04Z`) | METEOR-M2 4 | `37.88°` | `1001 s` / `4,097,912,832 B` (`-0.05%`) | `0` | `FAILED` (`no_signal_lock_or_flat_image`) | `evidence/real_pass_1/` |
| #2 (`14:05:21Z`) | METEOR-M2 3 | `49.38°` | `1021 s` / `4,180,426,752 B` (`-0.04%`) | `0` | `FAILED` (`no_signal_lock_or_flat_image`) | `evidence/real_pass_2/` |

- **Evidenced Decoder & Spectrum Findings (committed on `ss23`):**
  - Both captures completed with full byte counts (`1,000.47 s` and `1,020.61 s` of `1.024 MS/s` `cs16` IQ) and exited SatDump v1.2.2 cleanly (`decode_abort_reason: null`), producing `0`-byte `meteor_m2-x_lrpt.cadu` (`0` frames).
  - Raw `decode.log` files show no Viterbi/deframer lock in the single status line pair SatDump printed per file:
    - `evidence/real_pass_1/decode.log`: `Viterbi : NOSYNC BER : 0.406494, Deframer : NOSYNC` and `SNR : 0.000000dB, Peak SNR: 0.000000dB`.
    - `evidence/real_pass_2/decode.log`: `Viterbi : NOSYNC BER : 0.417480` / `0.423584, Deframer : NOSYNC` and `SNR : 0.000000dB, Peak SNR: 0.000000dB`.
  - **Pass #1 same-file PSD check:** Running `spectrum_compare.py` on Pass #1 (`t = 500.5 s` around TCA vs. `t = 10.0 s` pre-AOS noise reference in the same `.cs16` file, committed in `evidence/real_pass_1/spectrum_compare.txt`) measured an in-band excess over band edges of `-0.33 dB` (`largest |I| or |Q|: test 19353, ref 12697`). In that one 1-second slice there is no LRPT-shaped rise in the middle of the band; a usable LRPT signal would give several dB. One slice is not the whole pass: deferred follow-up (documented in `LIMITATIONS.md`): multi-slice `300, 400, 600, 700 s` PSD checks on Pass #1 were not re-run because the raw `.cs16` file is not committed.
  - **Unexplained broadband rise (same file):** every 20 kHz band is `+0.28` to `+1.42 dB` higher at `500.5 s` than at `10 s`, the outer bands (`-200` to `-160 kHz`) most, and the largest sample grew from `12697` to `19353`. So something broadband changed during the pass (local interference, gain, a nearby device), not a narrow carrier. Cause not known yet.
  - **Timed full-file decode verification (`evidence/unattended_run_1/timed_decode_verify.txt`):** Pass #1's `.cs16` resides on the office host, while running the updated `decode.py` (`state/satdump_cli/settings.json` with TLE auto-update set to `Never`) on a `4.24 GB` (`1,036 s`) `METEOR-M2 3` recording (`METEOR-M2_3_20261121T020850Z`) completed full-file demodulation cleanly (`0` CADU frames) without hanging on network TLE downloads.
- **Pass #2 `.cs16` note:** Pass #2's `4.18 GB` `.cs16` file is stored on the office Linux host (documented in `LIMITATIONS.md`: additional slices on the external `4.18 GB` Pass #2 `.cs16` file were not run; multi-slice `200–800 s` PSD checks on `METEOR-M2_3_20261121T020850Z` are committed in `evidence/unattended_run_1/spectrum_compare_20261121T020850Z.txt`).
  - **Not yet shown: that SatDump read the whole file.** Pass 1 (`4.10 GB`) decoded in `8 s` (about `125x` real time) with one progress line at `46%`, then `Demodulation finished`; Pass 2 (`4.18 GB`) in `21 s`.
    - **Timed re-decode attempt, 2026-11-20 (`evidence/real_pass_1/timed_redecode_check.txt`):** it did not reach the decode. The log loads the user settings and 15854 TLEs, prints the celestrak `GROUP=active` download address, and ends there; then `real 6m10,696s`, `user 0m0,039s`, and `total 0` (no output files). Limitation (`LIMITATIONS.md`): the log ends at the TLE download URL without a termination message, so whether SatDump hung on network fetch or was stopped manually cannot be distinguished from the log alone.
    - **Why it waited:** in SatDump 1.2.2 (`src-core/common/tracking/tle.cpp`, `autoUpdateTLE`) the TLE list is downloaded again at start-up when `tle_update_interval` (default `1 day`) has passed since the last download, with up to 10 tries per address, and the HTTP request sets no time limit (`src-core/common/utils.cpp`, `perform_http_request`). The 19 Nov decodes probably did not hit it because the TLEs had been downloaded less than a day earlier (not checked; `tles_last_updated` in your SatDump settings would show it).
    - **Risk to the pipeline:** at most once a day the first decode would wait for this download. If it takes longer than `decode_timeout_s = 300 s`, the decode is killed and the pass is `FAILED` (`decoder_error`) for a reason that has nothing to do with the radio.
    - **Fix (`instructor-solution-23-r3`):** SatDump reads `./settings.json` from the folder it starts in before `~/.config/satdump/settings.json`. `decode.py` now starts SatDump in `state/satdump_cli/`, writes `{"satdump_general": {"tle_update_interval": {"value": "Never"}}}` there, passes absolute file paths, and records `decode_cwd` in the sidecar. Check in the next `decode.log` that the line `Loading user settings settings.json` appears and no celestrak address follows. Test: `tests/test_step8_review_r3.py`.
    - Partly answered, on a different file (instructor round 1): `evidence/unattended_run_1/timed_decode_verify.txt` is a timed decode (`real 0m24,324s`) of the `1,036 s` unattended recording `METEOR-M2_3_20261121T020850Z` with TLE update disabled. Its log shows `Progress 20.4%` at `02:19:10`, `61.2%` at `02:19:20`, then `Done`, with `Viterbi : NOSYNC BER : 0.41` (random-looking bits, i.e. no usable signal) and `Deframer : NOSYNC`. So SatDump does process a whole file of this size in seconds and the problem is no signal, not an unread file. **Still open:** Pass 1 itself (`4.10 GB`, the `8 s` / `46%` decode) was never re-decoded with timing, and this check does not show the radio cause.
    - Note: the timed attempt ran at `09:35` ICT (`02:35 UTC`) on the local workstation `khanhtan` prior to the Session 24 unattended run.
- **Additional Local Bench Observations (not yet evidenced by a committed file on `ss23`):**
  - Offline re-decoding with `meteor_m2-x_lrpt_80k`, stationary spur inspection (`-43.5 / -44.0 kHz`, `rms` `~3600` vs `~600`), and the `Fitipower FC0013` `19.7 dB` tuner gain ceiling were observed locally on the `.cs16` files; raw benchmark artifacts for those checks are not committed on `ss23`.

## 4. Design-vs.-Code Deltas
All differences between the initial design (`pipeline-design/PIPELINE_DESIGN.md`) and the `ss23` codebase are documented in `pipeline-design/PIPELINE_DESIGN.md` §0 and tracked by commit (verified via `git show --stat`):
- **`9595b0a` (design) & `ca9192f` (`check.py`):** Replaced NOAA APT pixel-variance checks with Meteor-M LRPT CADU frame counting (`cadu_bytes // 1024`, `min_cadu_frames = 100` placeholder); v1 has no `DEGRADED` outcome for LRPT.
- **`9389d96` (`capture.py`):** Added `{out_file}` placeholder substitution in `--capture-cmd-override` so dry-run commands write where real captures write.
- **`db1d3eb` (`supervisor.py`, Step 6):** Implemented synchronous post-capture execution (`capture -> decode -> check -> store` sequentially in the supervisor) for v1 instead of a detached background chain.
- **`9a95bab` (`tests/conftest.py`, adopted from `instructor-solution-23-r1`):** Added `sys.path` setup so `pytest` imports stage modules from any working directory.
- **`61cf44f` (`trigger.py`, adopted from `instructor-solution-23-r1`):** Changed `check_clock_synced()` to fail closed (`return False`) when `timedatectl` cannot be executed.
- **`07d9d10` (`capture.py`, adopted from `instructor-solution-23-r1`):** Aligned abort reason codes with Design §7.1 (`capture_runtime_error` and `capture_incomplete`).
- **`7729827` (`supervisor.py`, adopted from `instructor-solution-23-r1`):** Added `already_started()` checking `passes/<pass_id>/sidecar.json` so a supervisor restart cannot re-capture an in-window pass into an existing pass directory.
- **`instructor-solution-23-r3` (`decode.py`):** SatDump runs in `state/satdump_cli/` with TLE auto-update off and absolute paths (see section 3). Not in the design; add it to `PIPELINE_DESIGN.md` §0 when you adopt it.

## 5. Thresholds & Known Gaps

### 5.1 Active Configuration Thresholds (`config/config.example.json`; live `config/config.json` is git-ignored)
- **Scheduling:** `min_max_elevation_deg = 30.0°`, `tle_max_age_hours = 72.0 h`, `pre_aos_margin_s = 60 s`, `post_los_margin_s = 60 s`, `min_inter_pass_gap_s = 10 s`, `refresh_interval_hours = 6 h`.
- **Storage & Retention:** `min_free_safety_gib = 10.0 GiB` (guard requires `>= 2 * expected_iq_bytes + 10.0 GiB`), `keep_captured_iq_hours = 48 h`, `keep_failed_iq_hours = 168 h`.
- **Capture & Decode Timeouts:** `capture_timeout_margin_s = 30 s`, `decode_timeout_s = 300 s`, `capture_incomplete` gate `< 50%` of `expected_iq_bytes`.
- **Quality Gate:** `min_cadu_frames = 100` (`1024` bytes/frame), explicitly flagged with `min_cadu_frames_is_placeholder: true`.

### 5.2 Known Gaps (Deferred to Session 24)
1. **No known-good LRPT pass yet:** `min_cadu_frames = 100` remains uncalibrated and full offline known-good replay stays `BLOCKED` until a pass achieves Viterbi/CADU lock.
2. **No `DEGRADED` classification for partial LRPT lock:** v1 maps any pass below `min_cadu_frames` to `FAILED`.
3. **Synchronous decode in v1:** A slow decode can delay triggering an immediately following pass if the inter-pass gap is short.
4. **Partial sample drops undetected:** Captures between `50%` and `99%` of `expected_iq_bytes` are not yet flagged as `DEGRADED` (`incomplete_iq_capture`).
5. **Decode completeness unproven:** see section 3, 'Not yet shown: that SatDump read the whole file'.
6. **RF link-margin bottleneck:** Insufficient SNR on `137.900 MHz` with the current whip antenna / dongle setup prevented Viterbi lock during Session 23.

## 6. Self-Check Answers
1. **Why does 120 s of off-pass RF noise produce 0 frames under the LRPT check, and why did pixel spread fail for APT?**  
   For analog APT, 8-bit pixel standard deviation failed to separate signal from noise because off-pass RF noise (`45.73`) produced higher pixel spread than an actual pass (`13.74` live / `45.50` offline). By contrast, digital Meteor-M LRPT uses OQPSK modulation with Viterbi convolutional error correction, sync-marker deframing, and Reed–Solomon parity checks, so random RF noise cannot pass those checks to produce valid `1024`-byte CADU frames (`0` frames on 120 s noise).
2. **Which pipeline stages could you test without an RTL-SDR dongle, and what did you use instead?**  
   Every stage except live RF reception was tested without a dongle: `plan.py` with live/cached TLEs; `trigger.py` with `monkeypatch`, `--min-free-gib`, and `flock` lock files; `capture.py` process/timeout handling with `--capture-cmd-override` (`sleep`, `false`, `true`); `decode.py` with `--decode-cmd-override` and pre-recorded `.cs16` files; `check.py` with synthetic `.cadu` files; and `store.py` / `supervisor.py` with synthetic sidecars, `--now-utc`, and `--dry-run`.
3. **What would count as "touching the pipeline" during an attended pass, and why does touching it make the result unusable as proof?**  
   During an attended pass, editing `config.json`, `schedule.json`, `sidecar.json`, or `catalogue.jsonl`, manually modifying files in `passes/` or `state/`, restarting `supervisor.py`, or adjusting the SDR dongle/antenna mid-pass all count as touching the pipeline. Any manual intervention breaks the chain of custody and makes it impossible to verify whether the recorded outcome and timestamps were produced autonomously by the code or rescued by human action.
4. **Name one difference between the design and the built code, and where are the differences written down?**  
   One concrete difference is that v1 runs `decode -> check -> store` synchronously inside `supervisor.py` (`db1d3eb`) rather than spawning a detached background worker chain, so a slow decode can delay the next pass's trigger. All design-versus-code differences and their commit hashes are recorded in `pipeline-design/PIPELINE_DESIGN.md` (§0) and `satops-pipeline/BUILD_NOTES.md` (§4).

### Round-2 Follow-Up Questions (Review §3)
1. **When does `check_clock_synced()` fail to run `timedatectl` (returning `False`), and what would go wrong if it returned `True` instead?**  
   `timedatectl` fails when the pipeline runs inside a minimal container/chroot without `systemd-timedated` or D-Bus running, or if the command times out or is missing from `PATH`. If `check_clock_synced()` failed open (`True`) while the host clock had drifted by several minutes, `supervisor.py` would trigger `capture.py` at the wrong UTC time—missing the satellite pass window or truncating the recording and writing wrong timestamps into `sidecar.json` and `catalogue.jsonl`.
2. **In `execute_pass()`, when is `passes/<pass_id>/sidecar.json` first written, and what happens to a pass whose capture crashes after that point?**  
   *(Corrected in `instructor-solution-23-r3`; the original answer said the file is written inside `run_trigger()` after the guards pass and that recovery deletes `raw_baseband_tmp*` files. Neither is in the code.)*  
   `sidecar.json` is first written by `execute_pass()` itself (`supervisor.py`, `update_sidecar` right after `os.makedirs(pdir)`), with the pass metadata, before `run_trigger()` runs and whatever the guards decide; `run_trigger()` then writes to it again, also when a guard fails (`SKIPPED`). If the supervisor dies after that point, the next start's `recover_orphans()` finds `state/inflight_<pass_id>.json` with a dead PID, marks the pass `FAILED` (`supervisor_restarted_mid_pass`), deletes the inflight file and runs `store`; it deletes no recording files. `already_started()` then skips the pass, because its `sidecar.json` exists. The same check also skips a pass that was only `SKIPPED` by a guard (for example dongle busy) if the supervisor restarts while that pass is still in its window, so it is never retried. In my own words: yes, for v1 that is acceptable because `run_trigger()` already wrote a final `SKIPPED` record to `catalogue.jsonl`, so skipping it on restart preserves the one-pass-one-catalogue-line invariant instead of creating duplicate entries (even though it trades away retrying a transient guard failure mid-pass).
3. **Why does `tests/conftest.py` exist, and what failed before it was added?**  
   `tests/conftest.py` inserts the parent `satops-pipeline/` directory onto `sys.path` at pytest startup. Before it was added, running `pytest` from the repository root (or `/tmp`) failed during collection across all 6 test files with `ModuleNotFoundError` because Python could not import top-level stage modules such as `check`, `plan`, and `trigger`.
