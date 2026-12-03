# Unattended 48-Hour Runs Report (`UNATTENDED_RUN.md`)

This report documents the two 48-hour unattended pipeline runs (`unattended-run-1` and `unattended-run-2`), evaluated strictly against raw artifacts, sidecars, logs, and acceptance criteria.

---

## 1. Run 1 (`unattended-run-1`) — Criteria Evaluation and Verdict

The primary 48-hour unattended run executed code version `9c846d78048810f3ee10b62e157e9481043a07f4` (`9c846d7`). Note that later hardening re-runs (`H1`–`H10`) were executed on a separate/later commit (`538491e`), not during the 48-hour run itself.

### Six-Criteria Evaluation Table (Run 1, code `9c846d7`)

| # | Criterion | Status | Evidence & Notes |
|---|---|---|---|
| 1 | Pass coverage & timing | **Met** | 6 of 6 scheduled passes captured with `0 s` timing error. |
| 2 | IQ capture size & decode completion | **Partly met** | 5 passes completed normally; `METEOR-M2_3_20261120T134201Z` (`89.82 deg`) ended `FAILED` (`capture_timeout`) with `2,119,284,736` bytes on disk while `sidecar.json` recorded `raw_iq_bytes: 0`. |
| 3 | Daily summary collected | **Not met** | No daily summary file was collected in the Run 1 evidence bundle. |
| 4 | Catalogue completeness (`outcome` and `reasons`) | **Partly met** | Passes had outcomes, but catalogue lines lacked `reasons`. |
| 5 | Clean end state | **Not met** | `raw_baseband_tmp.cs16` (`2,119,284,736` bytes) remained on disk inside `passes/METEOR-M2_3_20261120T134201Z/`. |
| 6 | Tag recorded in every sidecar | **Not met** | Sidecars recorded commit `9c846d78048810f3ee10b62e157e9481043a07f4` rather than a release tag. |

**Run 1 Verdict (for code `9c846d7`):** **Partly met** (criteria 3, 5, and 6 not met; criteria 2 and 4 only partly met; therefore an unconditional `PASS` is not supported by the run's own criteria).

---

## 2. Run 1 Pass Anomaly (`METEOR-M2_3_20261120T134201Z`)

- **Pass metadata (`sidecar.json`):** `satellite: "METEOR-M2 3"`, `norad_id: 57166`, `frequency_hz: 137900000`, `aos_utc: "2026-11-20T13:42:01Z"`, `los_utc: "2026-11-20T13:57:16Z"`, `max_elevation_deg: 89.82`, `planned_duration_s: 1035`, `actual_start_utc: "2026-11-20T13:41:01Z"`, `actual_stop_utc: "2026-11-20T13:58:46Z"`, `capture_abort_reason: "capture_timeout"`, `outcome: "FAILED"`, `outcome_reasons: ["capture_timeout"]`, `raw_iq_bytes: 0`.
- **Actual file & log observations:** `raw_baseband_tmp.cs16` is `2,119,284,736` bytes (`~2.0 GiB`), and `capture.log` (`171K`) continues logging `Wrote ... MB` up to `[13:58:46 - 20/11/2026] (I) Wrote 2118 MB`, followed by `(W) Signal Received. Stopping.`, `Thread stopped`, `Reattached kernel driver`, and `(I) Done! Goodbye` at `13:58:46Z` (`1,065 s` after `13:41:01Z`). At `1,024,000` samples/s (`cs16` = 4 bytes/sample = `4.096 MB/s`), `2,119,284,736` bytes corresponds to roughly `517 s` of baseband data, and the sidecar reported `raw_iq_bytes: 0` because the temporary file was not promoted/accounted for on timeout. A copy of `capture.log` is saved at `satops-pipeline/evidence/unattended_run_1/capture_METEOR-M2_3_20261120T134201Z.log`.
- **Code fix status:** Run 1 itself ran unpatched `9c846d7`; stall detection (`capture_stalled`), partial `.cs16` promotion to `raw_baseband.cs16` with retention metadata, and `raw_baseband_tmp` cleanup are now implemented in `satops-pipeline/capture.py` on branch `ss25`.

---

## 3. Schedule Refresh Cadence, End-of-Run Evidence, and Hardening Notes

- **Schedule refresh cadence:** Although a 6-hour refresh interval was intended/configured, `pipeline.log` in Run 1 shows `PLAN` entries spaced by up to ~12.5 hours because the wait loop waited until the next pass without re-evaluating refresh eligibility. Branch `ss25` adds `refresh_due()` inside the wait loop (guarding against triggering within `min_lead_s=120 s` of a pass) and `archive_schedule()` writing `logs/schedules/schedule_<UTC>.json`.
- **End-of-run evidence (`schedule_at_end.json`):** A service restart at `22 Nov 09:02:02 +07` (`02:02Z`) updated runtime state/schedule files after the run window had ended, so files captured post-restart reflect post-restart state rather than pre-stop state. Always stop the supervisor, collect evidence first, and only then restart.
- **Hardening log & commit provenance:** Raw outputs lost across reboots in `/tmp` are recorded as lost rather than reconstructed with fabricated quotes; re-runs write raw logs outside `/tmp` (`~/htest_logs/`), and test scenarios use `--fake-schedule` / overrides without touching live hardware.

---

## 4. RF Spectrum Verdict and Distinguishing Test

- **Verdict:** Radio reception on the reviewed LRPT pass remains **"not demonstrated"**.
- **Cause:** **"not established"**. In-band excess measurements near peak elevation (`+0.20`, `+0.57`, `-0.01`, `+0.17`, and `+0.02 dB`) show absence of a clear signal rather than a small link-margin deficit. Candidate explanations include LRPT transmitter off/inactive on `METEOR-M2 3` during those passes, frequency offset, or an antenna/feed/cable fault.
- **Separating test:** Compare `METEOR-M2 3` passes at the same UTC timestamps against public SatNOGS observation waterfalls/demodulator results for `METEOR-M2 3` (NORAD `57166`) to separate satellite transmitter state from local ground station hardware/frequency offset.

---

## 5. Zero-Intervention Verification (`hostname` and `git reflog`)

- **Host:** `khanhtan`
- **Git reflog (`git reflog --date=iso`):**
  - `2eb5510 HEAD@{2026-11-22 13:04:32 +0700}: commit: Session 25 (§9 Self-check): Add operator self-check answers to ASSISTANT_DESIGN.md`
  - `d861757 HEAD@{2026-11-22 13:02:51 +0700}: commit: Session 25 (Part F): Add DESIGN_REVIEW.md and refine ASSISTANT_DESIGN.md`
  - `7a23b45 HEAD@{2026-11-22 13:01:16 +0700}: commit: Add doc for SS25`
  - `6228bad HEAD@{2026-11-22 13:00:35 +0700}: commit: Session 25 (Part A-E draft): Add DATA_DICTIONARY.md, evidence_packet_example.json, golden_cases.md, and draft ASSISTANT_DESIGN.md`
  - `096ed93 HEAD@{2026-11-22 11:14:08 +0700}: checkout: moving from ss24 to ss25`
  - `c1e3c58 HEAD@{2026-11-22 11:05:43 +0700}: commit: Hardening (Session 24 Review §6.8): Record full H1-H10 raw test outputs in logs/hardening_tests.log and update UNATTENDED_RUN.md §3`
  - `9c846d7 HEAD@{2026-11-20 00:08:06 +0700}: commit: Unattended (§6): Initialize UNATTENDED_RUN.md for 48h run unattended-run-1`

---

## 6. Second 48-Hour Run (`unattended-run-2`) Summary

- **Window & code:** Started `2026-11-22 04:05:51Z` (`11:05:51 +07`) and collected after >48 hours on `2026-11-24 04:08:25Z` (`11:08:25 +07`) on host `khanhtan`, running code version `c1e3c583f063e5dcdd51f325b3b3503cb71f96ce` from `<USER_HOME>/satops-run/satops-pipeline`.
- **Passes & outcome:** Captured `6/6` passes (`METEOR-M2 4` at `2026-11-22T07:26:44Z`, `2026-11-22T19:54:22Z`, `2026-11-23T07:05:15Z`, `2026-11-23T19:32:49Z`; `METEOR-M2 3` at `2026-11-23T14:12:27Z`, `2026-11-24T02:39:14Z`) with worst timing error `+0 s`, lowest size ratio `0.9989` (`~4.11 GB`–`4.25 GB` per pass), `6/6` decodes completed, and all 6 passes recorded `FAILED` with `no_signal_lock_or_flat_image`.
- **Daily summaries, clean stop, and evidence:** Daily summaries (`daily_summary_2026-11-22.json`, `daily_summary_2026-11-23.json`, `daily_summary_2026-11-24.json`) are present, zero `inflight`, `.tmp`, or `raw_baseband_tmp` files remain, and supervisor PID `5509` was stopped cleanly via `SIGTERM` after collecting evidence into `<USER_HOME>/unattended_run2_evidence_20261124T040825Z`.

---

## 7. Review Questions (Answered in Own Words)

1. **Why does a run that captured 6 of 6 passes still not meet criterion 5?**
   Criterion 5 requires a clean end state with no leftover temporary or incomplete files in the run directory. Although all 6 passes were triggered and recorded, pass `METEOR-M2_3_20261120T134201Z` ended with `capture_timeout` and left a 2.1 GB `raw_baseband_tmp.cs16` file uncleaned on disk, directly violating criterion 5.

2. **What does `2,119,284,736` bytes tell you about when the capture stopped?**
   At `1,024,000` samples/s with `cs16` format (4 bytes per complex sample, or `4.096 MB/s`), `2,119,284,736` bytes equals roughly `517 s` of recorded IQ data (`2,119,284,736 / 4,096,000 ≈ 517.4 s`), which is about half of the `1,035 s` planned pass duration. This indicates baseband data collection stopped/stalled around halfway through the pass (`~13:49:40Z`) even though the recorder process was not terminated until `13:58:46Z` (`1,065 s` after start).

3. **Why can a validator not use an invented-number check on a packet whose `data_age_s` cannot be reproduced?**
   An invented-number check relies on verifying that every numeric value in the assistant's reply is deterministically derived from or present in the evidence packet and its underlying source files. If `data_age_s` cannot be reproduced from `built_at_utc` and `newest_row_utc`, the packet's own numbers are not traceable or verifiable, breaking the deterministic ground truth required to distinguish valid packet numbers from hallucinated ones.

4. **In `capture.py`, why is a partial file promoted to `raw_baseband.cs16` instead of being deleted, and what stops it filling the disk?**
   Promoting a non-empty partial capture to `raw_baseband.cs16` (with `raw_iq_partial: true` and the real `raw_iq_bytes` recorded) preserves whatever baseband signal was actually captured for post-pass diagnostics instead of silently discarding evidence or leaving orphaned `_tmp` files. Disk exhaustion is prevented by attaching `raw_iq_delete_after_utc` based on `keep_failed_iq_hours` so `store.py` prunes the partial file on schedule, alongside the pre-pass `min_free_gib` disk-space guard.
