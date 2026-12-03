# Capstone Release Checklist (`capstone-v1.1`)

## Part A — Final Testing Pass & Evidence

- [x] **A.1 Branch lineage verified (2026-12-02, `15d3196` -> `665d855`):** Created `ss34` from `ss33`, verified chained history through Sessions 31–34, and merged `instructor-solution-34-r1` (`665d855`).
- [x] **A.2 Clean clone & fresh virtual environment (2026-12-02):** Verified in fresh clones with a clean `.venv` installed solely from root `requirements.txt`.
- [x] **A.3 Full test suite (one command, 2026-12-02, `665d855`):** `env -u ANTHROPIC_API_KEY python3.11 -m pytest $(find . -maxdepth 3 -name "test_*.py" | sort) -v` -> **`198 passed`** (`0` skipped; includes `195` baseline tests plus `3` negative/positive scope-claim checker tests in `capstone/evidence/test_scope_claims.py`). Raw output recorded in `capstone/evidence/FULL_TEST_SUITE.txt`.
- [x] **A.4 All 12 requirements executed & saved under `capstone/evidence/` (2026-12-02, `665d855`):** Raw outputs committed for `REQ-C1`..`REQ-C3`, `REQ-T1`..`REQ-T3`, `REQ-A1`..`REQ-A3`, `REQ-O1`..`REQ-O3`, with `capstone/evidence/check_scope_claims.py` enforcing exit code `1` on unsourced quantities or unlabelled link/telemetry numbers (`capstone/evidence/README.md`).
- [x] **A.5 Nominal integration run determinism (`nominal_raan45_s11`, 2026-12-02, `44de239`):** Re-ran `run_capstone.py` in clean clone and compared `manifest.json` (`capstone/evidence/MANIFEST_COMPARISON.txt`). Identical deterministic fields: `run_id`, `data_type`, `seeds`, `outcome`, `failed_stage`, `failure_reason`, and `stages[*].(stage, status, output_file, detail)`.
- [x] **A.6 Hold-out check independence (2026-12-02, verified at `ss32-freeze-r2`):** Verified zero diff between tag `ss32-freeze-r2` and `HEAD` for `capstone/telemetry/detector.py`, `limits.json`, and `thresholds.json`. Hold-out `401–412` (`capstone/telemetry/holdout_r2_results.csv`: `10/10` faults detected within `360 s`, `2/2` decoys quiet, `0` false alarms) remains valid and unspent.
- [x] **A.7 Dashboard fault-injection spot check (2026-12-02, `4c28340` & `61b8c59`):** Tested `telemetry-dashboard/app.py` via headless Streamlit `AppTest` on empty CSV (`01_empty.csv`), single-row out-of-range CSV without timestamp (`02_single_bad_row.csv`), and missing-column CSV (`03_missing_col.csv`), confirming `0` uncaught exceptions and `0` green banners (`capstone/evidence/SPOTCHECK_DASHBOARD.txt`).

## Part B — README & Core Documentation

- [x] **B.1 Rewrite `README.md` (2026-12-02, `665d855`):** Capstone-centered landing page with all 8 required sections, 24 relative repository links fixed (replacing web-search URLs), and pasteable Quick Start commands.
- [x] **B.2 Finish `LIMITATIONS.md` (2026-12-02, `665d855`):** Consolidated all undetected, untested, assumed, and simulated items, including the honest `0/8` live LRPT capture result (`6` unattended + `2` attended passes, cause not established).
- [x] **B.3 Finish `ARCHITECTURE.md` (2026-12-02, `948f788`):** Documented narrow file interfaces, end-to-end data flow, and one paragraph per component on what it must never do.
- [x] **B.4 Finish `RUNBOOK.md` (2026-12-02, `948f788`):** Operational guide for `satops-pipeline` and `capstone/integration/run_capstone.py`.
- [x] **B.5 Finish `DECISIONS.md` (2026-12-02):** 7 key engineering decisions with rejected alternatives and rationales, with stray pasted script lines removed.
- [x] **B.6 Literal Stranger Test on `README.md` (2026-12-02):** Executed the exact `README.md` Quick Start commands verbatim in an empty folder with a fresh virtual environment.

## Part C — Claims Check

- [x] **C.1 Honest 14-row claims check table (`CLAIMS_CHECK.md`, 2026-12-02, `665d855`):** Audited every quantitative or capability claim across `README.md` and `LIMITATIONS.md`, recording `SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED`, and `OVERSTATED` findings against their deciding files.

## Part D — Repository Cleanup & Release Tag

- [x] **D.1 Secrets & PII audit (2026-12-02):** Confirmed zero API keys (`sk-ant`), `.env`, `api.txt`, `key.json`, or personal street addresses/private coordinates in working tree or git history.
- [x] **D.2 Archive review material (`docs/*.pdf`, 2026-12-02, `5e7142c` & `665d855`):** Removed all 71 session handout and review PDFs from the working tree; kept repository **private** because PDFs remain in git history (`docs/README.md` specifies publishing from a fresh export tree if made public later).
- [x] **D.3 Move obsolete NOAA scripts & organize legacy phase docs (2026-12-02, `fc55740` & `daa5cdc`):** Archived `NOAA19_*` scripts under `archive/noaa-apt-obsolete/` and moved Phase 1–2 standalone notes under `history/`.
- [x] **D.4 Resolve all `TODO` items (2026-12-02, `1107b8f` & `665d855`):** Resolved every `TODO` in active docs and updated `satops-pipeline/BUILD_NOTES.md` with exact `timed_decode_verify.txt` findings (`24.3 s`, `20.4% -> 61.2%`, `NOSYNC BER 0.41`).
- [x] **D.5 Merge to `main`, create new tag `capstone-v1.1` (leaving `capstone-v1.0` at `a23d0da`), and verify literally from tag clone (2026-12-02):**
  - Tag `capstone-v1.0` preserved untouched at `a23d0da`; new release tagged `capstone-v1.1` on `main`.
  - Literal Quick Start verification in `/tmp/satops-v1.1-verify` (cloned from `capstone-v1.1`, fresh Python `3.11.13` `.venv`, `requirements.txt` only):
    - Test suite command: `env -u ANTHROPIC_API_KEY .venv/bin/python -m pytest $(find . -maxdepth 3 -name "test_*.py" | sort) -v` -> `198 passed`
    - Integration command: `env -u ANTHROPIC_API_KEY .venv/bin/python capstone/integration/run_capstone.py --run-id quickstart_nominal --out-dir /tmp/capstone_quickstart --raan-deg 45.0 --tle-age-hours 6.0 --telemetry-seed 11` -> `outcome: "PASSED"` (`14` passes, `94.50 min`, `21.7728 MB`, `hk_delivered=0.5MB`, `flags=0`, `dashboard=success`).

## Round-2 Review Additions (2026-12-02)

- [x] **R2.1 Written review answers (`capstone/REVIEW_ANSWERS_S34.md`):** Answered all three round-1 review questions in 3–5 sentences each with exact file and line citations (`check_scope_claims.py`, `timed_decode_verify.txt`, `docs/README.md`).
- [x] **R2.2 Raw Quick Start terminal log (`capstone/evidence/QUICKSTART_V1_1.txt`):** Recorded timestamped terminal output (`2026-12-02T08:27:25Z`, tag commit `d50e537c4563a8b0413fb40e7b0fe0c9560b1e33`) from literal clean-clone execution of `capstone-v1.1`.
- [x] **R2.3 Hypothesis & next single-variable test (`README.md`, `LIMITATIONS.md`):** Added explicit `Hypothesis` paragraph explaining `0/8` live LRPT decodes without claiming an unmeasured cause and specifying the offline `80k` re-decode and outdoor V-dipole follow-up test.

## Session 35–36 Tag & Commit Mapping (`capstone-v1.2` -> `capstone-v1.3`)

- **`capstone-v1.2` Commit Mapping:** Because the public repository (`capstone-satops-ground-segment`) is published from a single-commit clean export tree excluding `online-presence/` and historical PDF files, public tag `capstone-v1.2` (`274e8b5`) and private tag `capstone-v1.2` (`4796292`) point to distinct commit hashes representing the same Session 36 v1.2 tree. Both tags remain preserved and reachable.
- **`capstone-v1.3` Final Presentation Release:** Incorporates Session 36 review fixes (`F1`–`F6`): real `presentation/demo_e3.py` execution log (`presentation/demo_e3_output.txt`) and genuine terminal captures in a fresh public clone, corrected orbit-baseline residual drift descriptions (`detector.py` / `thresholds.json`), accurate review attribution (`Slide 8`, `QA_PREP.md`, `SELF_CHECK_S36.md`), repository-grounded resume bullets, staggered `NEXT_STEPS.md` dates, and zero remaining instructor name strings in `anomaly-scenario/report_audit*.txt`.
