# Run log: `unattended-run-1`

## Start (from repository and host checks)

- Start: `2026-11-19T17:08:06Z` (`UNATTENDED_RUN.md`, commit `9c846d7`), service active since `Fri 2026-11-20 00:08:08 +07` (`2026-11-19T17:08:08Z`, `Main PID: 4375`, `NRestarts=0` throughout the 48h window).
- Tag `unattended-run-1` = `7074435`. HEAD in the service folder was `9c846d7`, one commit later, changing only `UNATTENDED_RUN.md` (`git diff --stat 7074435 9c846d7`), so the Python code was identical.
- Service folder: `<USER_HOME>/dev/satops-internship/satops-pipeline`.
- `state/fake_schedule.json` was **not** present during the run; `state/schedule.json` was generated and refreshed every 6 h from live Celestrak TLEs (`state/meteor.tle`).

## Expected passes

No pass list was saved before the start. `expected_passes_reconstructed.json` was rebuilt afterwards from `evidence/tle_2026-11-19.txt` with `reconstruct_pass_list.py` (same prediction and selection code as `plan.py`). It lists 6 passes at or above 30 deg:

| Satellite | AOS (UTC) | Max el |
|---|---|---|
| METEOR-M2 4 | 2026-11-19 19:19:33 | 38.2 |
| METEOR-M2 3 | 2026-11-20 02:32:10 | 49.2 |
| METEOR-M2 3 | 2026-11-20 13:42:02 | 89.8 |
| METEOR-M2 3 | 2026-11-21 02:08:50 | 89.4 |
| METEOR-M2 4 | 2026-11-21 07:48:28 | 49.7 |
| METEOR-M2 3 | 2026-11-21 13:19:01 | 49.4 |

## Stop (`RUN_END.txt`)

- Service stopped cleanly after >48 h (`sudo systemctl stop satops-pipeline`): `Sun 2026-11-22 00:17:23 +07` (`2026-11-21T17:17:23Z`, `code=exited, status=0/SUCCESS`, `NRestarts=0` across the 48h window).
- Evidence collected at `2026-11-22T02:04:17Z` (`RUN_END.txt`).
- Free disk space at end (`df -h <USER_HOME>/dev/satops-internship/satops-pipeline`): `/dev/sdb3`, Size `227G`, Used `83G`, Avail `133G` (`39%` used, with all 6 failed IQ captures retained within their 168 h retention window).
