# What each evidence file proves (and does not)

| File | How it was produced | Can it fail? | Limit |
| --- | --- | --- | --- |
| `REQ-C1/C2/C3`, `REQ-A3`, `REQ-O2` | pytest run of named tests (raw output) | yes | simulated inputs only |
| `REQ-T1/T2` | pytest run (raw output) | yes | placeholder limits |
| `REQ-A1/A2` | `run_evaluation.py` on the **development** seeds 101-107 | yes | development seeds. The hold-out proof is `capstone/telemetry/holdout_r2_results.csv` (seeds 401-412, run once) |
| `REQ-O1` | `compute_orbit_contacts.py` / `budget_output.txt` | yes (numbers differ) | one stand-in orbit, three RAAN phases |
| `REQ-T3`, `REQ-O3` | `check_scope_claims.py` (exits 1 on a missing source or status label) | yes | checks wording and labels in `CAPSTONE_SCOPE.md`, not that a cited number is true. Truth of numbers is checked in `CLAIMS_CHECK.md` |
| `FULL_TEST_SUITE.txt` | full pytest, clean venv | yes | one machine, Python 3.11 |
