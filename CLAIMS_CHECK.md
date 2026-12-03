# Claims Check (`CLAIMS_CHECK.md`)

Every number or capability claim in `README.md` and `LIMITATIONS.md`, classified `SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED` or `OVERSTATED` against the file that decides it. Rows 1-12 were opened and checked by hand in instructor review round 1 (2026-12-02); rows marked *(was ...)* record what the first version of the README claimed.

| # | Claim | Class | Deciding file | Note |
| --- | --- | --- | --- | --- |
| 1 | `198 passed` in a clean clone and venv, no API key | SUPPORTED | `capstone/evidence/FULL_TEST_SUITE.txt` | instructor run on Python 3.12 (author: 195 on 3.11 before 3 new checker tests); 2 warnings |
| 2 | 14-17 passes, 94.50-99.00 min/day, 21.77-22.81 MB/day net | SUPPORTED | `capstone/scope_numbers/raw_output.txt`, `budget_output.txt` | one stand-in orbit, 3 RAAN phases |
| 3 | 48.50 MB/day generated exceeds net by 25.69-26.73 MB/day | SUPPORTED | `budget_output.txt` | 48.50 - 22.81 = 25.69; 48.50 - 21.77 = 26.73 |
| 4 | E4: 19.2 kbps, housekeeping 0.5 MB delivered, 0 backlog | SUPPORTED | `capstone/evidence/REQ-O2.txt` | simulated |
| 5 | Hold-out 401-412: 10/10 faults within 360 s, 2/2 decoys quiet, 0 false alarms | SUPPORTED | `capstone/telemetry/holdout_r2_results.csv` | 12 rows, max latency 360, 0 false alarms; run once |
| 6 | Operator awareness 7590 s (E5), 8790 s (E6) | SUPPORTED | `capstone/integration/test_integration_review_r1.py` | simulated |
| 7 *(was: "7 passes, 0/7")* | 6 unattended passes, all FAILED; 2 attended passes also 0 CADU; 0/8 decoded | SUPPORTED | `satops-pipeline/evidence/unattended_run_1/catalogue.jsonl`, `BUILD_NOTES.md` | the first README said 7; the catalogue has 6 |
| 8 *(was: cause is indoor antenna SNR)* | The cause of the failed captures is the indoor antenna | UNSUPPORTED | `timed_decode_verify.txt` shows `NOSYNC BER 0.41` (no signal) but not why | README now says the cause is not established |
| 9 | Dashboard: 0 exceptions, 0 green banners on empty / bad-row / missing-column CSVs | SUPPORTED | `capstone/evidence/SPOTCHECK_DASHBOARD.txt` | |
| 10 *(was: "all 12 PASS")* | All 12 requirements PASS | OVERSTATED | `capstone/evidence/README.md` | REQ-T3 and REQ-O3 evidence was a grep dump that cannot fail; now `check_scope_claims.py` (exit 1 on a problem). REQ-A1/A2 evidence is development seeds, hold-out is row 5 |
| 11 | Quick Start clone command can be pasted | CONTRADICTED (fixed) | `README.md` | the first version contained a markdown link inside the bash block |
| 12 | README links open the evidence files | CONTRADICTED (fixed) | `README.md`, `DECISIONS.md` | 24 links pointed to a web search instead of the file |
| 13 | Code licence MIT | SUPPORTED | `LICENSE` | |
| 14 | Python 3.11.13 on Ubuntu | SUPPORTED for the author's machine | `RELEASE_CHECKLIST.md` | also works on 3.12 (instructor run) |

How to re-check: open the deciding file and find the quoted number. A claim with no deciding file is `UNSUPPORTED` until one is added.
