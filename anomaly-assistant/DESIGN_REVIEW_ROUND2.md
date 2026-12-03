# Design review, round 2 (instructor review of commit 2eb5510)

Round 1 (`DESIGN_REVIEW.md`, findings R1-R5) stays as it is. This round lists what a check against the files found, and where each finding was applied in `ASSISTANT_DESIGN.md` or the examples.

| ID | Finding | Disposition | Applied in |
|---|---|---|---|
| S1 | Dev / hold-out seeds 101-103 / 201-203 could not exist: `make_scenario.py` used `secrets` and had no seed option | Accepted | `make_scenario.py --seed/--stages-dir/--key-dir` (same seed, same scenario up to floating-point digits); section 9 now names seeds and their fault families |
| S2 | `data_age_s` 3,748,980 in the example matched no time in the file; replaying a 9 Oct scenario in Nov makes every packet stale | Accepted | Section 3 (replay clock, `stale_limit_s` 3600), `check_packet.py` recomputes it; open question 2 closed |
| S3 | `source_ref` `thresholds.json:9` was the text `"NOMINAL",`; `attitude_step_dps` is line 12 | Accepted | `ref_expect` in the packet, checked by `check_packet.py` |
| S4 | The example flag (value 0.11209 at 02:04) is not what the detector emits: `attitude_step_rule` flags 02:05:00 with medians 0.00992 -> 0.10894 | Accepted | New `flag` item copies the detector's own flag plus the medians behind it (section 3) |
| S5 | `golden_cases.md` had 1 good and 3 bad replies against 6 and 7 promised | Accepted | `golden/` with 6 cases and 9 bad replies, index in `golden_cases.md` |
| S6 | R1 was marked Accepted but no `max_evidence_items`, `max_packet_chars`, `before_median`, `after_median`, `delta` existed | Accepted | `limits` in every packet, `split` and `channels` statistics, section 3 |
| S7 | 'stayed between' came from 4 sampled rows; 'ruling out a ground-chain fault' from one row | Accepted | `stat` / `ground` items over the whole window; golden replies use them |
| S8 | Rule 4 undefined, rule 2 skipped `next_checks` | Accepted | Section 5: channel-like token definition, stated limit, rule 2 covers all text fields |
| S9 | Injection section generic | Accepted | Section 7 lists the untrusted strings in this project's data and which reach the packet; case 5 |
| S10 | 'Price check date' next to a TODO | Accepted | Section 10: no date, no price, until checked |
| S11 | Review commits 6228bad / d861757 / 2eb5510 within four minutes, no transcript | Not fixable by editing | Do a real fresh-session review and keep its transcript as `DESIGN_REVIEW_ROUND3.md` |
