# Design Review, Round 3 (Fresh Independent Review of Session 25 Artifacts)

## 1. Review Scope and Method
Independent fresh-session review of `anomaly-assistant/ASSISTANT_DESIGN.md`, `anomaly-assistant/evidence_packet_example.json`, `anomaly-assistant/golden_cases.md`, `anomaly-assistant/allowlist.txt`, and `anomaly-scenario/make_scenario.py` on branch `ss25`.

## 2. Findings and Dispositions

| ID | Finding | Disposition | Action / Target |
|---|---|---|---|
| R3-1 | Replay clock vs. wall clock must remain explicit in both packet metadata and `validate.py` stale checks so replayed historical scenarios do not trigger false stale rejections. | Accepted | Enforced via `clock`, `newest_row_utc`, `data_age_s`, and `stale_limit_s` in `evidence_packet_example.json` and `check_packet.py`. |
| R3-2 | `E6` (`flag_summary`) depends on `pandas` and `health-monitoring/health_check.py` when recounting flags; environments running minimal Python without `pandas` will skip `E6` recount unless `python3.11` / virtualenv with `pandas` is used. | Noted | Documented runtime dependency (`python3.11` with `pandas`) and keep deterministic checks for non-pandas fields. |
| R3-3 | Ground-chain triage rule (Rule 6) requires explicit handling when ground telemetry (`rx_snr_db`, `frames_received`, `frames_crc_fail`) is present or absent (`case2_ground` vs. `case4_missing_data`). | Accepted | Covered in `ASSISTANT_DESIGN.md` §5 and `golden_cases.md` (`good_case2`, `bad_rule6b_ground_ignored`, `good_case4`). |
| R3-4 | Untrusted strings in telemetry/commands/sidecars must remain quoted data inside the evidence packet and never enter system prompts directly. | Accepted | Covered in `ASSISTANT_DESIGN.md` §7 and `golden_cases.md` (`good_case5`, `bad_injection_followed`). |

## 3. Readiness for Session 26
Packet format, seed reproducibility (`make_scenario.py --seed`), and golden cases are consistent and ready for implementing `evidence.py`, `schema.json`, and `validate.py` in Session 26.
