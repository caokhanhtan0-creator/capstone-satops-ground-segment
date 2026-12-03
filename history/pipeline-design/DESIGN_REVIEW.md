# Pipeline Design Independent Reviews (`DESIGN_REVIEW.md`)

**Target Document:** `pipeline-design/PIPELINE_DESIGN.md`  
**Review Methodology:** Three independent fresh-session Claude Code audits covering all six pipeline stages on paper (`Round 1`: Stages 1 & 5; `Round 2`: Stages 3 & 6; `Round 3`: Stages 2 & 4). Every raw prompt and output transcript is preserved verbatim below, followed by the author's disposition table indexed by `PIPELINE_DESIGN.md` section.

---

## Round 1 — Independent Review of Stage 1 (`plan.py`) & Stage 5 (`check.py`)

### 1.1 Raw Unedited Output (Round 1 Fresh Session)

```text
❯ Act as an independent software engineer who has to implement Stage 1 (plan.py) and Stage 5 (check.py) on paper using ONLY pipeline-design/PIPELINE_DESIGN.md. Do not modify any files. List every single ambiguity, missing detail, undefined schema edge case, or threshold gap where you would have to guess during implementation.

I'll read the design doc as my only source, then work through Stage 1 and Stage 5 as if implementing them.

  Read 1 file

I read PIPELINE_DESIGN.md only, and worked through writing plan.py and check.py line by line. Below is everything where I would have had to stop and guess. Line references are to the file as committed.
```

---

Blockers — I cannot write the code at all without an answer

B1. state/schedule.json has no schema. It is the sole output of Stage 1 and the sole input of Stage 2, and the only description is prose: "sorted UTC pass list with SCHEDULED / SKIPPED tags & reasons" (line 100). config.json (§6.3) and sidecar.json (§6.2) both get full literal JSON examples; schedule.json gets none. I do not know field names, nesting, whether there is a top-level envelope (generated_at_utc, horizon_start/end, tle_epoch_utc, schema_version) or just a bare array, or whether SKIPPED entries carry the same fields as SCHEDULED ones. Any choice I make is a coin-flip that Stage 2 must match. This is the single largest gap in the document.

B2. expected_duration_s does not exist. The Stage 5 row (line 104) declares its input as sidecar.json (expected_duration_s) — that field is absent from the §6.2 schema. I must derive it, and the three candidates differ materially:
- los_utc − aos_utc = 948 s (matches the worked example: expected_lines: 1896 = 948 × 2 ✓)
- scheduled_stop − scheduled_start = 1068 s
- actual_stop − actual_start = 1067 s in the example

That is a 12.6 % swing on line_ratio, straight across the 0.80 and 0.30 decision boundaries. I would guess AOS–LOS because the example arithmetic confirms it — but then see C4 below, which makes that choice systematically wrong.

B3. TLE source is unspecified. EA-5 and §7.2 row 2 say "Celestrak/Space-Track" (lines 38, 275) with no URL, no group/query form (GROUP=noaa vs per-satellite CATNR=), no format (FORMAT=tle vs 3le vs JSON), no timeout, no retry count, and no User-Agent. Space-Track requires credentials and config.json has no auth section at all, so I would have to assume Celestrak and hardcode a URL that belongs in config.

B4. The reason-code vocabulary contradicts itself in three places, and §7.1 declares itself closed and mandatory ("must emit reason strings strictly from this controlled list", line 247):

┌─────────────────────────┬────────────────────────────────────┬───────────────────┐
│     §7.1 canonical      │          Contradicted by           │       Where       │
├─────────────────────────┼────────────────────────────────────┼───────────────────┤
│ overlap_lower_elevation │ overlap_with_higher_elevation_pass │ D3, line 112      │
├─────────────────────────┼────────────────────────────────────┼───────────────────┤
│ dongle_unavailable      │ dongle_not_found_or_busy           │ Test F1, line 295 │
├─────────────────────────┼────────────────────────────────────┼───────────────────┤
│ capture_timeout         │ capture_process_hung               │ Test F4, line 298 │
└─────────────────────────┴────────────────────────────────────┴───────────────────┘

Acceptance criterion 8.2.3 (line 312) requires the fault tests to demonstrate "the exact promised outcome", so this is not cosmetic — the tests as written will fail against a §7.1-conformant implementation. overlap_lower_elevation is a plan.py string, so it blocks my stage directly.

---

Stage 1 — plan.py

TLE acquisition and ageing

P1. Epoch age or fetch age? EA-5 says "checks TLE epoch age" (line 38); §6.1 says the cache stores a "fetch timestamp" (line 144). These routinely differ by 12–24 h because Celestrak publishes elements whose epoch is already hours old. The 72 h gate lands on different sides depending on which I pick.

P2. Age measured at what instant? plan.py runs now, but schedules passes up to 24 h out. A TLE 60 h old at plan time is 84 h old at a pass tomorrow morning. Does the gate apply at plan time, per-pass at AOS, or both? sidecar.json["tle_age_hours"] (line 179) has the same ambiguity — the example shows 9.5 with no stated anchor.

P3. Per-satellite or whole-file? noaa.tle holds three objects with three independent epochs. If NOAA-15's element set is 80 h old and NOAA-19's is 2 h old, does the whole plan go tle_stale_or_unavailable, or just NOAA-15's passes? The doc only ever says "cached TLE age" in the singular.

P4. Download succeeded but the data is stale. Line 100 only defines fallback "if TLE download fails". There is no rule for a successful fetch returning elements with an epoch > 72 h old (common during Celestrak outages), nor for a 200-OK response containing an HTML error page. Related: nothing mandates validating the download (line-count, TLE checksum digit, all three NORAD IDs present) before it overwrites a known-good cache, and the atomic-write discipline of D6 is scoped only to sidecars and the catalogue.

P5. "Marks all passes SKIPPED" is undefined when there are no passes. If noaa.tle is missing entirely, I cannot propagate an orbit, so there is no pass list to tag. Does plan.py emit an empty array, or synthetic placeholder entries? Those entries would need aos_utc, los_utc and max_elevation_deg — all unknowable. The stale-but-present case (I can compute, with degraded accuracy, then tag each entry SKIPPED) and the missing case are two completely different code paths given one reason code.

P6. No warning-level marker in the vocabulary. Reusing a 70 h-old TLE "logs warning" (line 100), but §7.1 has no warning code except iq_pruning_error, so a pass captured on near-stale elements carries nothing machine-readable in its sidecar. There is also no tle_warn_age_hours in config.json, despite D2 (line 111) naming 48 h as the drift point that matters, EA-5 naming 24–48 h, and the config naming 72 h. Three numbers, one knob.

P7. Name/ID matching rule. config.json uses "NOAA-15" (hyphen) plus norad_id; Celestrak's TLE title line is NOAA 15 (space); pass_id uses NOAA-19. Do I match by NORAD catalogue number (line 1, cols 3–7) or by title string? A normalization rule is never stated, and it recurs in check.py (C8).

Pass prediction

P8. No horizon elevation for AOS/LOS. config.json has min_max_elevation_deg but nothing defining the elevation at which a pass begins. 0.0° and 5.0° produce dramatically different durations — and duration drives expected_lines, the disk budget, and expected_iq_bytes. The §3.2 durations imply ~0°, but I would be guessing.

P9. No stated tolerance against the §3.2 table. The document presents Gpredict's numbers as ground truth, but TODO #4 (line 337) hasn't even chosen between skyfield and ephem. Must plan.py reproduce 03:44:50 exactly, or is ±5 s acceptable? Without a tolerance there is no pass/fail criterion for my unit tests. Related: altitude_m: 15.0 is not stated as MSL or ellipsoidal, and no refraction model is specified.

P10. Sub-second rounding rule. Six of the twelve rows in §3.2 have an HH:MM:SS duration exactly 1 s below the AOS→LOS delta while the parenthesised seconds match it (row 1: 03:33:14→03:47:38 is 864 s, printed 00:14:23 (864 s); same pattern in rows 3, 4, 9, 10, 11). That is the signature of a true duration like 863.6 s being floored in one column and rounded in the other. So AOS/LOS carry sub-second precision, and I need an explicit rule for (a) truncate-vs-round when formatting YYYYMMDDTHHMMSSZ for pass_id, and (b) floor/round/ceil for expected_lines = 2 × duration.

P11. Boundary operator conflict on the elevation gate. §1.3 line 20 says "the > 30° maximum elevation quality threshold"; §3.2, D3 and §7.1 all say ≥ 30.0 / skip when < 30.0. I also need to know whether the comparison runs against the full float or the 2-dp rounded value (29.996 → 30.00).

Overlap resolution

P12. Raw window or margin-adjusted window? Row 1 of §3.2 quotes both ("Overlaps by 168 s raw (288 s w/ margins)", line 54) and never says which one is the rule. Both numbers are arithmetically correct, so the example cannot disambiguate. A pair with a 100 s raw gap overlaps under one rule and not the other. D2's rejection of a 180 s margin "because it causes unnecessary overlap" (line 111) hints at margins, but hints aren't a spec.

P13. No minimum inter-pass gap. Row 8 notes the schedule "requires dongle release immediately after Pass #7" with a 63 s margined gap (lines 60–61), and §4/D2 both reference USB init latency of "several seconds" — but there is no min_inter_pass_gap_s in config.json and no rule for a 5 s gap. Is that an overlap conflict or an accepted back-to-back?

P14. The resolution algorithm is only defined pairwise. With three passes where A↔B overlap and B↔C overlap but A↔C do not, "capture the higher-elevation pass" is ambiguous: greedy descending-elevation selection, a single pairwise sweep, and an iterative re-check all yield different schedules. Does a pass that loses an overlap free its window for a third pass? The single two-pass worked example cannot settle this.

P15. No tie-break on equal elevation. Two overlapping passes at identical max_elevation_deg — earlier AOS? longer duration? satellite priority? D3's "what would make me change it" column explicitly says a priority rule does not exist yet (line 112).

P16. Multi-reason semantics. outcome_reasons is an array. Can a pass be simultaneously below_min_elevation and overlap_lower_elevation? I assume elevation is evaluated first and sub-threshold passes never enter overlap resolution — but under the stale-TLE path, does tle_stale_or_unavailable replace or append to a pre-existing below_min_elevation? Ordering and dedup rules are unstated.

Lifecycle and outputs

P17. Planning horizon and refresh semantics. D1 recomputes "at startup and every 6 hours" (line 110) over what is described as a "Current 24h pass schedule" (line 145). Is the window [now, now+24h], or aligned to UTC midnight? And on refresh, does schedule.json get replaced or merged? Replacement loses the day's audit trail that D8's daily summary needs; merging requires an identity rule (P18). Neither is specified.

P18. pass_id is not stable across refreshes. <SAT>_<YYYYMMDDTHHMMSSZ> is derived from predicted AOS (line 115 / line 166). Fresh TLEs 6 h later shift AOS by a few seconds, producing a different pass_id for the same physical pass — hence a second pass directory and a duplicate catalogue row. There is no identity-matching rule (e.g. same satellite within ±5 min of a known AOS) and no "already triggered / already captured" guard in plan.py.

P19. Rewriting schedule.json under a live reader. The 6-hourly refresh can land while Stage 2 is reading or while a capture is in flight. Atomic .tmp + os.replace() is mandated only for sidecars and the catalogue (D6); nothing says schedule.json must be written atomically, and nothing says what happens to an in-progress pass whose entry is rewritten.

P20. A pass already in progress at plan time. A pass that began 3 minutes ago: include, truncate, or drop? Same question for one straddling the now+24h horizon. §7.1 is a closed vocabulary and contains no code for "pass partially elapsed" or "beyond horizon", so I cannot tag such an entry legally.

P21. Does plan.py create pass directories and sidecars for SKIPPED passes? §6.1 says passes/ holds "one folder per attempted or skipped pass" (line 151), but the seven sub-threshold passes never reach Stage 2, and Stage 2 is the stage documented as writing SKIPPED sidecars (line 101). Meanwhile the Stage 1 row lists schedule.json as its only file output. So: do the five below-elevation passes get folders, sidecars and catalogue rows, or not? If yes, 8.2.2's "no null or TODO values" (line 311) is unsatisfiable for a pass that was never captured.

P22. Log format is undefined. "UTC log lines" (line 100) — plain text or JSONL? Timestamp format? Level names? Does plan.py append to the shared logs/pipeline.log or its own file? D8 rejects "log files only" partly because they grow to "multi-megabyte", implying rotation matters, but no rotation or retention policy is given. 8.2.1 requires "continuous UTC timestamps" to prove unattended operation, which makes the log a verifiable artifact with no spec.

P23. --dry-run is underdetermined. §8.1 item 2 (line 292) says dry-run "injects a synthetic pass starting 2 minutes in the future and lasting 30 seconds". Which stage injects it — plan.py? Which satellite, which NORAD ID, which max_elevation_deg (it must be ≥ 30 to survive my own filter), and does it bypass the TLE age gate? A 30 s pass yields expected_lines = 60, which also has to be legal downstream.

P24. Does --now-utc also fake the TLE clock? For test F2 (5-day-old TLE, network disabled), is age computed against the injected --now-utc or the real wall clock?

P25. Exit codes. Unspecified for every stage. Does plan.py return non-zero when all passes are SKIPPED for stale TLE? The supervisor's restart behaviour under Restart=always depends on this.

---

Stage 5 — check.py

Inputs and invocation

C1. Which PNG? Stage 5's input is the glob products/*.png (line 104), D7 and §5.1 test only APT-A.png, §6.1 says products/ also holds "raw, Channel A/B, MCIR" images, and acceptance 8.2.2 requires both APT-A.png and APT-B.png to exist. If APT-A.png is good and APT-B.png is missing, the §5.1 table produces CAPTURED while 8.2.2 fails. MCIR composites are never mentioned in any check.

C2. The exact filenames are unverified. TODO #2 (line 335) admits the installed SatDump version string isn't even recorded, yet APT-A.png and the dataset.json key names are hardcoded throughout §5.1 and §7.1. SatDump's APT output naming has varied across versions.

C3. dataset.json structure is asserted, not verified. Top-level "timestamp" and "satellite" keys are assumed. What is the behaviour on KeyError, on malformed JSON, or on a zero-byte file? None of those map to a §5.1 row.

C4. line_ratio has no ceiling, and will be systematically > 1.0. Capture runs AOS−60 s to LOS+60 s (1068 s for pass #2), but expected_lines is derived from the 948 s AOS–LOS window. If the decoder emits lines across the full recording, real-world line_ratio sits near 1.126, not 1.0 — which silently shifts the effective meaning of the 0.80 and 0.30 thresholds. And no upper bound is defined, so a ratio of 5.0 (wrong input file, duplicated decode) still scores CAPTURED. The document never reconciles "expected = AOS–LOS × 2" with "captured = AOS–LOS + 120 s", nor states whether APT lines are even produced below the horizon.

C5. Does check.py run when decode failed? §5.1 row 3 assigns "decoder non-zero exit or missing APT-A.png/dataset.json" → decoder_error, but §4's Stage 4 row says decode marks decoder_error on non-zero exit. If SatDump exits 0 and writes nothing, which stage owns it? And if products/ doesn't exist, is check.py invoked at all, or does the supervisor skip it? Its declared inputs simply won't be there.

C6. Test F6 directly contradicts §5.1 row 3. F6 (line 300) feeds "a flat 1-color PNG (0 variance)" into check.py and demands FAILED (no_signal_lock_or_flat_image). But that fixture has no dataset.json — and missing dataset.json is defined as decoder_error. F6 also has no sidecar.json, so expected_lines is unknown and line_ratio is uncomputable; and the fixture's required height is never stated. The fixture is underspecified and, as described, produces the wrong code.

C7. Standalone mode has no CLI surface. Build order step 2 (line 322) and §8.1 item 3 (line 293) both require check.py to run against <USER_HOME>/live_output/2026-09-04_07-35_noaa_apt_137.912 MHz/, a directory with no sidecar.json. The documented CLI is only --config --pass-dir --now-utc — there is no --expected-lines, --satellite, or --sidecar override, so the primary test path has no entry point.

Metrics

C8. dataset.json["satellite"] == target_satellite is exact string equality (line 114) against the sidecar's "NOAA-19". SatDump may write NOAA 19, NOAA-19, noaa19, or NOAA. The doc confirms it writes the generic "NOAA" on noise but never records what it writes on success. With no normalization rule, the likely outcome is a false satellite_id_mismatch → DEGRADED on every good pass.

C9. image_pixel_std has no definition of the pixel domain. Unspecified: (a) which image; (b) grayscale conversion — APT-A may open as L, I;16, or RGB, and std over three channels ≠ std over luminance; (c) bit depth normalization — on a 16-bit PNG the std is ~257× larger, so the 12.0 gate passes unconditionally and the flat-image guard silently dies; (d) whether the sync pulses and the 16-step telemetry wedge columns are included, since those are high-contrast by construction and bias std upward on a partially-locked image.

C10. D7's parenthetical is garbled. "(at 2 lines/s of AOS–LOS duration, derived from APT-A.png height; non-stub size > 1000 bytes)" (line 116) conflates expected_lines (from duration) with image_lines (the measured PNG height). I believe the intent is image_lines = PNG height, but the sentence says the expectation is derived from the measurement, which would make line_ratio ≡ 1.0.

C11. The > 1000 bytes PNG threshold is orphaned. It appears only in D7's prose. It is not among the "three independent checks", has no row in §5.1, no reason code in §7.1, and no entry in config.json — yet apt_a_png_bytes is a required checks field. What outcome does a 900-byte PNG produce? Is it "missing APT-A.png" (decoder_error) or "flat image" (no_signal_lock_or_flat_image)?

C12. timestamp > 0 is a weak check with no cross-validation. Any stale or garbage positive epoch passes. Comparing dataset_timestamp against aos_utc would catch a decode of the wrong recording, but no tolerance — or requirement — is given.

C13. No thresholds in config.json. The doc states three times that 0.80, 0.30 and 12.0 are "uncalibrated placeholders to be tuned on real passes", yet §6.3 has no quality section. Tuning therefore means editing source. 2.0 lines/s and the 1000-byte floor are equally hardcoded.

Decision table

C14. §5.1 row 8 contradicts §7.1. Row 8 (line 130): valid_lock == false, any line_ratio, std > 12.0 → DEGRADED (satellite_id_mismatch). §7.1 (line 262): no_signal_lock_or_flat_image fires on "...or line_ratio < 0.30" with no lock qualifier. So the input {lock: false, ratio: 0.10, std: 20.0} is DEGRADED by §5.1 and FAILED by §7.1. Precedence is undefined.

C15. satdump_valid_lock conflates two distinct failures and mis-labels one of them. It is timestamp > 0 AND satellite == target. When it is false because the timestamp is invalid but the satellite name is correct, §5.1 row 8 still reports satellite_id_mismatch — a wrong diagnosis. Worse, §7.2 row 7 (wrong frequency → timestamp: -1.0) expects FAILED, but if local RFI pushes std above 12.0 the table routes it to DEGRADED (satellite_id_mismatch). The checks dict needs separate dataset_timestamp_valid and dataset_satellite_match booleans; it only carries the conflated one plus raw values.

C16. Failure mode #10 is undetectable by the specified checks. §7.2 row 10 (line 283) promises DEGRADED for "valid line count but severe noise banding" — but a pass with lock=true, ratio ≥ 0.80, std > 12.0 has exactly one row in §5.1, and it yields CAPTURED. TODO #6 (line 338) concedes the metric doesn't exist. The failure table promises an outcome the algorithm cannot produce.

C17. §5.1's band notation excludes a sliver. Row 6 writes 0.30 .. 0.79; §7.1 and §7.2 row 9 write 0.30 <= line_ratio < 0.80. A ratio of 0.795 has no §5.1 row. The half-open interval is clearly intended, but the table as written is incomplete.

C18. The re-decode in §7.2 row 8 is unimplementable as specified. "Rejects mismatched metadata; re-runs offline decode once using the satellite ID recorded in sidecar.json" (line 281) breaks on five counts: (a) it requires Stage 5 to invoke Stage 4, violating the one-way DAG of §4 and the "stages connected strictly through files" principle; (b) the documented decode_command has no satellite-ID argument — satdump noaa_apt baseband ... where noaa_apt doesn't distinguish 15/18/19 — so there is no flag to change; (c) the retry's output destination is undefined (overwrite products/? a products_retry/?); (d) there is no retry_count field in the sidecar to make "once" enforceable across restarts; (e) the raw IQ may already have been pruned.

Sidecar write-back

C19. Read-modify-write race on sidecar.json. §6.2 says the sidecar is "updated atomically after Stages 3, 4, and 5" (line 162), while D4/§4 run Stage 4 as an asynchronous background worker so the supervisor can trigger the next pass. Two processes doing read → modify → os.replace() on one file is a lost-update bug. No file locking, no field-ownership partition, no merge protocol is defined. Concretely: checks.iq_file_bytes and expected_iq_bytes are written by Stage 3, so check.py must merge into checks, not overwrite it — and that merge rule is never stated.

C20. Outcome precedence. If the sidecar already says FAILED (capture_incomplete) from Stage 3, may check.py overwrite it with CAPTURED when the decode happens to look fine? The only guidance is "never promotes an empty or flat noise image to CAPTURED" (line 104). I need an explicit rule that terminal outcomes are sticky.

C21. Who sets the retention fields? raw_iq_kept and raw_iq_delete_after_utc are derived from the outcome, which is Stage 5's product, but Stage 5's declared outputs are only outcome, outcome_reasons and checks. The anchor is verifiable from the example (actual_stop_utc + 48 h ✓), but: the config key is keep_failed_iq_hours while D4 applies 168 h to FAILED and DEGRADED — name/semantics mismatch. And for a SKIPPED pass there is no IQ file at all, yet raw_iq_path looks mandatory; null is forbidden by 8.2.2.

C22. No required/optional annotation anywhere in §6.2. The schema is presented solely as a fully-populated CAPTURED example. For SKIPPED and FAILED passes, actual_start_utc, capture_command and every checks subfield are meaningless — omitted, null, or sentinel? check.py has to parse whatever Stage 2 wrote. There is also no JSON Schema file and no schema_version field, which is a notable omission given the document explicitly plans to revise thresholds and fields after calibration.

C23. Partial checks dict. If APT-A.png is missing, do image_lines / line_ratio / image_pixel_std appear as null, as 0, or not at all? Downstream, Stage 6 writes a CSV (see X3) whose columns must be stable.

C24. Does check.py write atomically itself? D6 mandates .tmp + os.replace() for the finalized sidecar at Stage 6. Whether the Stage 5 intermediate update must be atomic is unstated — and given C19, it must be.

C25. No stage timestamps in the sidecar. §1.2 asserts that "the resulting UTC log files and JSON sidecar prove every stage's execution and outcome" (line 17), but §6.2 carries only capture-time fields: no decode_started/ended_utc, no checked_at_utc, no stored_at_utc. The sidecar as specified cannot discharge the claim §1.2 makes for it. Relatedly, pipeline_git_commit is a single field for six stages that may run hours apart across a git pull — which stage stamps it?

C26. Exit code for a FAILED outcome. Does check.py return 0 (the check ran correctly; the pass is bad) or non-zero (the pass is bad)? F6 demands it "must mark FAILED", not what it must return. The supervisor's control flow depends on the answer.

C27. No declared dependencies for image work. Pillow/numpy are never mentioned; requirements.txt appears only in TODO #4 for the orbital library.

---

Cross-cutting

X1. capture_command and tool_version are literal TODO strings in the schema (lines 182, 184), while acceptance 8.2.2 requires a sidecar with "no null or TODO values". The schema as published cannot satisfy the acceptance criterion.

X2. PIPELINE.md is a dangling dependency. The 30° threshold, the ~30–40 dB gain, and the frequency list are all justified by citation to PIPELINE.md §1/§2/§3/§5. Working from this document alone, those are unverifiable — and §1.3 notes PIPELINE.md itself still contains unfilled ___ placeholders.

X3. catalogue.csv vs catalogue.jsonl. The Stage 6 row names both ("appended row in catalogue.csv / catalogue.jsonl" and "rather than corrupting catalogue.csv", line 105); §6.1's tree, D6 and §7.1 name only catalogue.jsonl. If a CSV exists, its column set is pinned by whatever check.py puts in checks — so this reaches my stage.

X4. Three different numbers govern TLE freshness — 24–48 h (EA-5), 48 h (D2's change-trigger), 72 h (tle_max_age_hours) — with only the last one in config.

X5. expected_iq_bytes ownership. It appears in checks but is needed by Stage 2's disk guard before any capture exists. Does plan.py compute it into schedule.json, or does Stage 2? The formula is inferable and self-consistent (1068 s × 4,096,000 = 4,374,528,000 ✓), but the owner isn't.

X6. Margin application ownership. scheduled_start_utc / scheduled_stop_utc live in the sidecar (written by Stage 2), yet overlap resolution in Stage 1 already needs the margined windows (P12). Both stages must apply the same margins from config, with no statement of which is authoritative — a duplicated-logic drift risk.

---

What I'd flag as highest-value to resolve first

1. B1 — publish a literal schedule.json example. Nothing in Stage 1 is testable without it.
2. B2 + C4 — define expected_duration_s explicitly, and decide whether line_ratio is measured against the AOS–LOS window or the margined capture window. As written, every healthy pass will score ~1.13 against thresholds that were reasoned on a 1.0 scale.
3. B4 — reconcile the F1/F4/D3 reason strings with §7.1, or acceptance criterion 8.2.3 cannot pass.
4. P12 + P14 — state the overlap rule as a formula (which windows, which algorithm, which tie-break).
5. C14 + C15 — split satdump_valid_lock into two booleans and fix the §5.1 row 8 / §7.1 contradiction.
6. C19 — define the sidecar write protocol, given that Stage 4 is explicitly asynchronous and concurrent with Stage 3 of the next pass.
7. C9 — pin the pixel domain and bit depth for image_pixel_std. On a 16-bit PNG the flat-image guard fails open, which is precisely the "false-green CAPTURED" that D7 and 8.2.3 exist to prevent.

Two things I checked and found internally consistent, for what it's worth: the IQ-byte arithmetic (1068 s × 4,096,000 = 4,374,528,000 matches the sidecar example exactly), and the retention anchor (actual_stop_utc + 48 h = the example's raw_iq_delete_after_utc). The expected_lines: 1896 = 948 s × 2 relationship also holds — which is what makes C4's margin mismatch so easy to miss.

### 1.2 Disposition Table (Round 1)
| Finding | Decision | Section Updated & Resolution |
| :--- | :--- | :--- |
| **B1** (`schedule.json` lacks schema) | **Accepted** | **§6.4** — Added literal `state/schedule.json` JSON schema with envelope and sorted `passes[]` array. |
| **B2, C4** (`expected_duration_s` & `line_ratio` ceiling) | **Accepted** | **§5.1, §6.2, §6.3, §6.4** — Added `aos_duration_s` and `scheduled_duration_s`; set `expected_lines = round(aos_duration_s * 2.0)` and `max_line_ratio: 1.25`. |
| **B3** (TLE source URL & fetch params) | **Accepted** | **§6.3** — Added Celestrak URL, `timeout_s: 15`, `retry_count: 2`, and `user_agent` to `config.json`. |
| **B4** (Reason-code mismatches vs. §7.1) | **Accepted** | **§5** (D3), **§7.1, §8.1** (`F1`, `F4`) — Aligned all strings to `overlap_lower_elevation`, `dongle_unavailable`, and `capture_timeout`. |
|**P1–P5, X4** (TLE epoch age at `aos_utc`, validation, missing TLE) | **Accepted** | **§4.2** (`Stage 1`), **§6.3** — Standardized per-satellite epoch age at aos_utc against single `tle_max_age_hours: 72` knob; added modulo-10 checksum validation and atomic `.tmp` write. |
| **P6** (Warning code in §7.1 for near-stale TLE) | **Rejected** | **§6.2, §7.1** — Near-stale TLEs (`<= 72 h`) are recorded via `tle_age_at_aos_hours` in `sidecar.json` and `WARN` lines in `pipeline.log` rather than adding a separate outcome reason code. |
| **P7–P25, X5, X6** (Horizon, rounding, `>= 30.0`, greedy overlap, refresh matching, log format, `--dry-run`, exit codes) | **Accepted** | **§1.3, §4.1, §4.2** (`Stage 1`), **§6.3** — Defined `horizon_elevation_deg: 0.0`, `>= 30.0°`, greedy `(-max_elevation_deg, aos_utc, norad_id)` selection with `min_inter_pass_gap_s: 10`, `±300 s` refresh ID preservation, `YYYY-MM-DDTHH:MM:SSZ [LEVEL] [STAGE] message` log format, and exit `0`/`1` contract. |
| **C1–C15, C17–C27, X1, X3** (8-bit grayscale `std`, split lock booleans, `classify_pass()`, `catalogue.jsonl` only, dependencies) | **Accepted** | **§4.2** (`Stages 5–6`), **§5** (`D7`), **§5.1**, **§6.2, §6.3, §6.5, §7.2** (`Row 8`) — Scaled `I;16` PNGs to 8-bit `0..255`, split `dataset_timestamp_valid` and `dataset_satellite_match`, removed backward Stage 5 → Stage 4 re-decode, standardized on `catalogue.jsonl`, and listed `Pillow`/`numpy`. |
| **C16** (Failure Row 10 noise-banding metric) | **Deferred** | **§7.2** (`Row 10`), **§10** (`TODO #5`) — Marked explicitly as `Not detected in v1` until clean vs. noisy APT sync-pulse correlation is calibrated in Session 23/24. |
| **X2** (`PIPELINE.md` placeholders) | **Deferred** | **§1.3, §6.3** — `PIPELINE.md` belongs to Session 8; all automated operational parameters are self-contained in `config/config.json`. |

## Round 2 — Independent Review of Stage 3 (`capture.py`) & Stage 6 (`store.py`)
### 2.1. Raw Unedited Output (Round 2 Fresh Session)
❯ Act as an independent software engineer who has to implement Stage 3 (capture.py) and Stage 6 (store.py) on paper using ONLY pipeline-design/PIPELINE_DESIGN.md. Do not modify any files. List every single ambiguity, missing detail, undefined schema edge case, or concurrency/error-handling gap where you would have to guess during implementation.

I'll read the design document carefully, as an implementer would.

  Read 1 file

I read the design end-to-end as the only input. Below is everything I would have to guess to write capture.py and store.py. I've split hard blockers (cannot write the code at all) from under-specified behaviour (can write code, but my guess is as likely to be wrong as right), and I cite PIPELINE_DESIGN.md lines.

---

A. Hard blockers — no implementation possible

A1. The capture command does not exist. capture_command is literally "TODO_VERIFIED_LIVE_CMD" (:231), D5 defers it (:122), and TODO #1 (:430) is still open about whether satdump can write raw baseband headlessly or whether rtl_sdr is used. Stage 3 is that command — the whole stage is a TODO.

A2. The rtl_sdr fallback silently invalidates the rest of the spec. D5 (:122) says the fallback records .cu8. But rtl_sdr emits 8-bit unsigned I/Q = 2 bytes/sample, while every byte figure in §3.3 (:76–82), expected_iq_bytes: 4374528000 (:337, :243), the 0.50 * expected_iq_bytes gate (:110), the filename raw_baseband.cs16 (:188), baseband_format: "cs16" (:287) and the Stage 4 --baseband_format cs16 flag (:232) all assume 4 bytes/sample. If I take the fallback, every one of those is wrong by 2× and the decode command is wrong. Nothing says which branch to build, or whether the byte math is conditional on the branch.

A3. Stage 3's declared inputs are not in the sidecar schema. Row 3 (:110) says it reads frequency_hz, sample_rate_hz, gain_db, scheduled_duration_s from sidecar.json. The sidecar example (:207–254) contains frequency_hz and scheduled_duration_s but has no sample_rate_hz, no gain_db, no baseband_format — and neither does schedule.json (:316–345). No stage owns them in §6.2 (:198–202). So: do I read SDR settings from config.json instead (making the sidecar a non-reproducible record), or does Stage 2 copy them in (contradicting the published schema)? Guess required.

A4. catalogue.jsonl has no schema. It is called "single canonical catalogue format" (:113) and is the output of Stage 6, the subject of acceptance criterion 2 (:409) and of build-order Step 1 (:419) — and it is never defined anywhere in the document. Full sidecar copy? Subset? Extra catalogued_at_utc? Field order? I would be inventing the pipeline's primary index format from nothing.

A5. No path configuration exists. config.json (:260–310) has no paths block: no pipeline root, passes/, state/, logs/, or catalogue path. Stage CLIs only accept --config, --pass-dir, --now-utc (:97). So store.py cannot locate catalogue.jsonl, state/active_pass.json, or the other pass directories it must prune — except by assuming CWD or by walking up from --pass-dir. raw_iq_path is stored repo-relative (:251), which breaks under a systemd unit with a different WorkingDirectory. Pure guesswork.

---

B. Stage 3 (capture.py) — ambiguities and gaps

Timing and duration

B1. Who waits for AOS? Stage 2 does "pre-pass guards" (:109) with no stated lead time; Stage 3 "runs SDR capture" (:110). Nothing says whether capture.py blocks until scheduled_start_utc or is invoked exactly at it. This determines whether guard results are stale by 60 s or by an hour.

B2. Late start → what duration? If capture.py starts at AOS−10 s instead of AOS−60 s, do I record scheduled_duration_s (overrunning scheduled_stop_utc and eating the 63 s inter-pass gap at 14:57 UTC, :62) or scheduled_stop_utc − now (shortening the file and tripping the 50 % gate, B7)? Undefined.

B3. What stops a normal capture? "Closes and releases the USB SDR device handle immediately at actual_stop_utc" (:110) implies capture.py signals the recorder. But §7.2 #4 (:379) models the stop as subprocess.run(..., timeout=...) raising TimeoutExpired → capture_timeout. If the tool has no self-terminating -n/--timeout flag, every capture ends by signal and I cannot distinguish a normal stop from a hang. The normal-stop mechanism is never specified.

B4. subprocess.run cannot implement the stated kill sequence. §4.1 says "sends SIGTERM/SIGKILL" (:110); §7.2 #4 says "SIGTERM (then SIGKILL after 5 s)" (:379); and the cited API subprocess.run(timeout=...) does neither (it kill()s). I must switch to Popen + terminate() + wait(5) + kill(). Also unstated: is the 5 s grace inside or on top of the +30 s budget, and does the dongle count as released at SIGTERM or at reap?

B5. actual_stop_utc is undefined. Signal sent, process reaped, or file closed/fsynced? The next pass's trigger depends on it, and the example (:222) shows it exactly equal to scheduled_stop_utc, which a real SIGTERM round-trip never produces.

B6. --now-utc semantics in a stage that must run in real time. With an injected clock (:97), are actual_start_utc/actual_stop_utc derived from the injected value (so F4's mock produces fake stamps) or from the wall clock? Is the timeout measured against injected or real time? Both readings are defensible and they produce different F4 output.

Completeness and failure classification

B7. The 50 % gate's denominator is unspecified. iq_file_bytes >= 0.50 * expected_iq_bytes (:110) — is expected_iq_bytes the schedule's precomputed value (:337), or recomputed from the actual recorded wall time? A deliberately shortened capture (B2) fails under the first reading for no real fault. The 0.50 constant and the +30 s timeout and the 5 s SIGKILL grace are all hardcoded literals absent from config.json (:295–309 has no such keys), unlike every other threshold.

B8. Simultaneous failures have no precedence rule. Timeout and short file is the common case (killing a hung recorder usually yields a short file). capture_timeout or capture_incomplete? §5.1's classify_pass collapses both into one opaque "<runtime_abort_code>" (:137–138). outcome_reasons is an array (:236) but §5.1 returns a single primary reason — may Stage 3 write two?

B9. Stage 3 is told to "mark FAILED" but does not own outcome. Row 3 (:110) and §7.1 (:362–363) say Stage 3 marks FAILED; §6.2 gives Stage 3 only actual_*, capture_command, checks.iq_file_bytes, checks.expected_iq_bytes and a vague "Stage 3 failure status if aborted" (:199), while outcome/outcome_reasons are Stage 5-owned (:201). So does Stage 3 write outcome: "FAILED" (violating disjoint ownership, the document's own concurrency guarantee) or write some unnamed private flag that Stage 5's runtime_aborted input reads? classify_pass takes runtime_aborted as a parameter (:134) but no sidecar field carries it. This is the single biggest contract hole on the Stage 3 side.

B10. Does Stage 4 run after a Stage 3 failure? Nothing says. If decode is skipped, Stage 5 never runs, so raw_iq_kept / raw_iq_delete_after_utc (Stage 5-owned, :201) stay null and Stage 6 can never prune that pass's .cs16 — a permanent disk leak on exactly the failure path that retains IQ for 168 h (:121). If decode does run on a truncated file, Stage 5 must reconcile the sticky FAILED (:112) with missing APT-A.png, which its own precedence table maps to decoder_error (:161), overwriting the real cause.

B11. Mid-capture runtime errors have no reason code. Recorder exits non-zero at t+200 s (dongle yanked, ENOSPC, USB reset): §7.1 has no code for it. dongle_unavailable and insufficient_disk_space are SKIPPED-only (:357, :361) and the pass is already running. EA-6's disk guard (:41) is pre-pass only — there is no mid-capture free-space monitor despite the stated consequence being "crashing the recorder and potentially destabilizing the host OS". I'd have to fold all of these into capture_incomplete and lose the cause.

B12. No retry policy. Transient device error 10 s into a 1068 s window: retry, or abandon the whole pass? Unspecified.

B13. Degenerate inputs. Behaviour undefined for scheduled_duration_s null/0/negative, now > scheduled_stop_utc at invocation, a pass dir that already contains raw_baseband.cs16 (re-run: overwrite, refuse, or suffix?), and a missing/corrupt sidecar.json. For the last, the exit contract (:98) only grants exit 1 for "corrupt configuration files" — is a corrupt sidecar a config file or a recorded FAILED?

Files, locking, logging

B14. .tmp promotion rules on failure. Does a 0-byte or truncated capture still get renamed raw_baseband.cs16.tmp → raw_baseband.cs16 (:110)? If not, the orphan .tmp is invisible to Stage 6's pruner, which only scans .cs16 (:113) — a second disk leak. Note also that "atomic .tmp + os.replace()" (D6, :123) is a meaningless guarantee for a 4 GB file streamed over 18 minutes; nothing specifies fsync of the file or the parent directory before the rename, so the claimed crash-safety isn't actually achievable as written.

B15. No dongle lock for Stage 3. state/active_pass.json is created by Stage 2 (:109) and deleted by Stage 6 (:113); capture.py is never told to acquire, check, or hold it. Since §8.1 #1 (:393) requires every stage to be runnable standalone, two concurrent capture.py runs will both claim the SDR with no serialization. No advisory-lock scheme (flock, pidfile) is defined anywhere.

B16. active_pass.json has no schema. Stage 2 writes it, Stage 6 deletes it, Stage 2 reads it for crash recovery (:109, F5 :401) — contents never specified. Does it carry pass_id, PID, pass_dir, start time? F5 ("place an orphaned active_pass.json on disk") is untestable without it, and I can't tell whether Stage 3 should be refreshing a heartbeat in it.

B17. capture.log format contradicts the logging standard. §4.1 mandates YYYY-MM-DDTHH:MM:SSZ [LEVEL] [STAGE] message for "stage-specific logs inside passes/<pass_id>/" (:95–96), while §6.1 defines capture.log as "Raw stdout/stderr from capture command" (:189). Both cannot hold. Also unspecified: stdout and stderr merged or separate, append or truncate on re-run, and — since decode.py is an async worker (:111) writing to the same logs/pipeline.log concurrently with a live capture — whether appends need O_APPEND/locking or line-size limits to avoid interleaving.

B18. SDR hardware settings have no config surface. 1 PPM TCXO is in the hardware baseline (:6) but there is no ppm_correction key; no device_index / serial for multi-dongle hosts; gain_db: 35.0 (:286) is not a value R820T2 supports (gains are quantized — nearest-below? nearest? error?); agc: false and bias_tee: false (:287–288) map to flags of an unknown tool (A1). Second-resolution timestamps throughout (:221–226) leave truncate-vs-round unspecified, which shifts duration arithmetic by up to a second.

B19. Test F4 is unimplementable with the specified CLI. F4 requires "mock capture script sleeping 60 s with 5 s timeout" (:400), but the timeout is derived as scheduled_duration_s + 30 and there is no --timeout override and no capture-binary override in the CLI (:97) or in config.json. I'd have to invent both flags (or a 0-second-duration sidecar hack) to make a mandatory acceptance test runnable.

---

C. Stage 6 (store.py) — ambiguities and gaps

What the stage actually is

C1. "Store" stores nothing new. Inputs list products/ and raw_baseband.cs16 (:113) but no described operation touches them — there is no archive destination, no copy, no checksum, no compression. Either those inputs are spurious or an archival step is missing from the description.

C2. Who invokes it, for which passes? Failure mode #1 says a Stage 2 SKIPPED pass "writes sidecar and appends to catalogue" (:376) — but appending is Stage 6's job (:113), and a SKIPPED pass never passes through Stages 3–5. Does the supervisor call store.py directly on SKIPPED passes? And Stage 1 SKIPPED passes get no folder at all (:108) — are they in the catalogue? Acceptance criterion 2 (:409) doesn't say, so "catalogue completeness" is unverifiable.

C3. Does it validate? Unspecified whether store.py must reject a sidecar with outcome: null (check never ran), an unknown schema_version (:208, no migration policy), or a reason code outside §7.1 — even though §7.1 says all catalogue.jsonl entries "must emit reason strings strictly from this controlled list" (:351), which implies enforcement somewhere.

Atomicity, concurrency, idempotency

C4. The append model is self-contradictory. §4 says "appends one JSON object line" (:113); §7.2 #11 says "Writes to .tmp first so existing catalogue.jsonl is never truncated" (:386). Those are two different algorithms: O_APPEND write vs. full-file copy-rewrite-os.replace. The rewrite model is O(n) and silently destroys concurrent appends from another pass's store run; the append model has no .tmp at all. No file lock is specified either way, and a single write() of a multi-KB JSON line is not atomic, so interleaved partial lines are possible under the append model.

C5. No idempotency or dedup. catalogue.jsonl is append-only (:193) with no uniqueness rule on pass_id. A supervisor restart, a manual re-run, or the operator re-decode path for DEGRADED passes (:112) each produce duplicate lines. Nothing says to check stored_at_utc != null and skip.

C6. No ordering or crash-recovery rule between the two writes. Sidecar stored_at_utc write and catalogue append — which first? A crash between them leaves either a pass marked stored with no catalogue line, or a catalogue line with an unmarked sidecar. No reconciliation procedure is defined, and the append-only format can't be repaired in place.

C7. Read–merge–write is asserted safe but isn't. §6.2 (:197) presents re-read → merge → os.replace() as the concurrency solution. os.replace is atomic, but the read-modify-write sequence is not: two stages interleaving lose the earlier update. The design relies entirely on disjoint key ownership plus an unstated assumption that stages never overlap on the same pass — an assumption that B10/C8 break. No lock is specified.

C8. Deleting active_pass.json in Stage 6 is a concurrency bug as specified. Stage 6 "deletes state/active_pass.json" (:113), but Stage 4 is explicitly async and may finish long after LOS (:111, TODO #3 :432). Meanwhile Stage 2 needs the dongle 63 s later (:62, :119). So either (a) the lock blocks the next pass until pass A's decode+check+store finish — directly contradicting the stated reason for making decode async — or (b) pass B's trigger has already overwritten active_pass.json, and pass A's store.py deletes pass B's live lock, after which a crash during pass B leaves no orphan for F5 recovery to find. There is exactly one lock file for a design that explicitly permits overlapping pass lifecycles. I cannot resolve this without a decision.

storage_write_error

C9. It contradicts the exit-code contract. §7.1 lists storage_write_error as a FAILED outcome (:369) — and recorded outcomes imply exit 0 (:98). But §4.1 also says exit 1 on "unrecoverable filesystem errors", which is precisely what this is. Which exit code? With Restart=always (:118) this determines whether the supervisor restart-loops on a full disk.

C10. It is self-defeating and violates ownership. If the disk I/O that failed is the sidecar write, I cannot record FAILED in the sidecar. The stated fallback is logging the JSON to pipeline.log (:386), which leaves sidecar and catalogue permanently inconsistent with no reconciliation tool. Worse: Stage 6 owns only stored_at_utc (:202), so overwriting a CAPTURED pass's outcome with FAILED breaks both the ownership rule and the sticky-failure philosophy — a perfectly good decoded pass is relabelled a failure because of a transient write error. Intended or not? Unspecified.

Pruning

C11. Scope is undefined. "Prunes .cs16 files past raw_iq_delete_after_utc" (:113): only this pass, or a global sweep of passes/? If global, do I read every sidecar.json on every store run (hundreds of reads per pass, and growing)? Is there an index? Nothing says.

C12. Unprunable passes leak disk. raw_iq_delete_after_utc is Stage 5-owned (:201), so any pass that failed before Stage 5 (B10) has it null and is never pruned. Same for .cs16.tmp orphans (B14). Given the 7-day worst case already consumes 149 GB of 235 GiB (:82), unbounded leakage is a real operational risk.

C13. Post-prune metadata goes stale and I'm not allowed to fix it. After deleting the IQ, raw_iq_kept: true and raw_iq_path (:251–252) are now lies — but both are Stage 5-owned (:201) and Stage 6 owns only stored_at_utc (:202). Do I violate ownership, or leave the record wrong? The already-written catalogue line can't be corrected at all under an append-only format.

C14. No guard against pruning in-use files. A manual re-decode of a DEGRADED pass (:112) reads the .cs16 that a concurrent store.py may be deleting. No lock, no "in use" marker.

C15. The retention baseline is unstated. The example raw_iq_delete_after_utc: 2026-11-15T04:01:38Z (:253) is actual_stop_utc + 48 h, not checked_at_utc + 48 h (:226). §4 just says "+48 h" (:112). Stage 6 can't re-derive or sanity-check the value without knowing the base, and the two bases differ for any pass with a slow decode.

C16. Pruning errors: scope and reporting. iq_pruning_error is "warning only" (:370) — but if a global sweep hits one PermissionError, does the sweep abort or continue to the remaining files? Is the warning recorded in the pass's own sidecar (ownership again) or only in pipeline.log? §7.2 row 12 (:387) is malformed — its "What the Pipeline Does" column is missing entirely and the outcome text sits in the wrong column — so the intended behaviour isn't even legible.

Serialization details

C17. No canonical JSON rules. Key order, ensure_ascii, separators, trailing newline, and float formatting are all unspecified — yet the example shows suspiciously round values (line_ratio: 1.127 at :244, image_pixel_std: 42.7 at :245), implying a rounding convention that is never stated. Two implementations will produce diff-noisy, non-byte-reproducible catalogues.

C18. No fsync policy. os.replace() is atomic with respect to readers but gives no durability across power loss without fsync on the file and the parent directory. Given EA-3 is explicitly about power/sleep interruptions (:38), this omission matters and is nowhere addressed.

C19. Acceptance test 3 is unimplementable for store.py. §8.1 #3 (:395) says store.py is tested against <USER_HOME>/live_output/2026-09-04_07-35_noaa_apt_137.912 MHz/. That folder is raw SatDump output with no sidecar.json — which is exactly why check.py was given --standalone (:97, :112). store.py has no equivalent flag and no listed stage-specific options, so as written the test cannot run.

---

D. Cross-cutting items that block both stages

┌─────┬────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┬─────────────────────┐
│  #  │                                                                                      Gap                                                                                       │        Line         │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D1  │ runtime_aborted / pre_guard_failed / decoder_or_file_invalid are classify_pass parameters with no corresponding sidecar fields — the inter-stage channel for failure state is  │ :134–138            │
│     │ undefined                                                                                                                                                                      │                     │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D2  │ Field-ownership table conflicts with the stage-behaviour table: Stages 2/3/4 are all told to "mark FAILED" while Stage 5 exclusively owns outcome/outcome_reasons              │ :109–112 vs         │
│     │                                                                                                                                                                                │ :198–202            │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D3  │ --min-free-gb (GB) vs min_free_safety_gib: 10.0 (GiB) — unit mismatch in the same guard, and the guard formula mixes bytes and GiB without conversion                          │ :97, :306, :41      │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D4  │ No reason codes exist for "decode never ran", "check never ran", or mid-capture device/disk loss                                                                               │ §7.1                │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D5  │ No field records actual recorded duration or sample-drop count, despite failure mode #9 being about sample drops                                                               │ :384                │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D6  │ pipeline_git_commit (:234) — behaviour undefined for a dirty tree or non-git deployment, yet acceptance criterion 2 forbids TODO strings (:409)                                │                     │
├─────┼────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┼─────────────────────┤
│ D7  │ tool_version is "TODO_SATDUMP_VERSION" (:231) and TODO #2 (:431) notes satdump --version doesn't print a version — acceptance criterion 2 forbids leaving it as a TODO string  │                     │
└─────┴────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┴─────────────────────┘

---

Summary

store.py is scheduled as build-order Step 1 (:419) — "so every subsequent stage has a standard output target" — but its output format (catalogue.jsonl) is the one artifact in the document with no schema, its path is unresolvable from the config, its append is specified two contradictory ways, and its lock-deletion behaviour is unsound for the concurrent-pass model the design elsewhere requires. capture.py is scheduled as Step 5 (:423) and its central command is still an open TODO.

If I had to start today, the minimum decisions I'd need from the author are: A1/A2 (which recorder, and therefore which byte math), A4 (catalogue schema), A5 (path resolution), B9/D1/D2 (how Stage 3 hands a failure to Stage 5 without violating key ownership), C4 (append vs. rewrite, and the locking model), and C8 (how one active_pass.json serves overlapping pass lifecycles). Everything else in this list I could paper over with a documented assumption; those seven would make the code wrong rather than merely opinionated.

### 2.2 Disposition Table (Round 2)
| Finding | Decision | Section Updated & Resolution |
| :--- | :--- | :--- |
| **A1** (capture_command is `TODO`) | **Accepted** | **§1.3, §5 (`D5`), §6.2, `satdump_evidence.txt` (§2, §5)** — Probed and verified `satdump record --source rtlsdr --samplerate 1.024e6 --frequency <HZ> --gain 35 --baseband_format cs16 --timeout <SEC>` on real hardware (`RECORD_EXIT_CODE=0`). |
| **A2** (`rtl_sdr` `.cu8` fallback vs. 4-byte `cs16`) | **Accepted** | **§5** (`D5`) — Removed implicit `.cu8` fallback; v1 strictly uses 4-byte `cs16` (`4,096,000 B/s`). |
| **A3** (`sample_rate_hz`, `baseband_format`, `gain_db` in `sidecar.json`) | **Accepted** | **§6.2** — Added SDR settings to `sidecar.json` under Stage 2 ownership. |
| **A4** (`catalogue.jsonl` lacks schema) | **Accepted** | **§6.5** — Defined canonical sorted JSONL schema and `fcntl.flock(state/catalogue.lock)` append rules. |
| **A5** (`config.json` lacks `paths` block) | **Accepted** | **§6.3** — Added `"paths"` block (`base_dir`, `state_dir`, `passes_dir`, `logs_dir`, `catalogue_file`). |
| **B1–B8, B12–B14, B17–B19** (Timing, late start truncation, `Popen` `SIGTERM`+`5s`+`SIGKILL`, `os.fsync()`, F4 CLI flags) | **Accepted** | **§4.1, §4.2** (`Stage 3`), **§8.1** (`Test F4`) — Specified remaining-window truncation on late start, `subprocess.Popen` kill sequence, `os.fsync()` promotion, and `--timeout-override` / `--capture-cmd-override` flags. |
| **B9–B11, D1–D5** (Inter-stage abort fields, Stage 5 always-run, `capture_runtime_error`, `--min-free-gib`, `recorded_duration_s`) | **Accepted** | **§4.1, §4.2** (`Stages 3–5`), **§5.1, §6.2, §7.1, §8.1** (`Test F3`) — Added `trigger_abort_reason`, `capture_abort_reason`, `decode_abort_reason`, and `recorded_duration_s` to `sidecar.json`; mandated Stage 5 always runs; added `capture_runtime_error` and aligned `--min-free-gib`. |
| **B15, B16, C8** (Single `active_pass.json` race condition) | **Accepted** | **§4.2** (`Stages 2, 3, 6`), **§6.1, §7.1, §7.2** (`Row 6`), **§8.1** (`Test F5`) — Replaced `active_pass.json` with `state/sdr_lock.json` (released by Stage 3 at `actual_stop_utc`) + per-pass `state/inflight_<pass_id>.json` (deleted by Stage 6). |
| **C1–C7, C9–C19** (Catalogue locking/idempotency, `storage_write_error` exit `1`, global pruning sweep, post-prune `raw_iq_kept: false`, standalone `store.py`, Row 12 formatting) | **Accepted** | **§4.1, §4.2** (`Stage 6`), **§6.2, §6.5, §7.2** (`Rows 11–12`), **§8.1** (`Test 3`) — Added `fcntl.flock` + `os.fsync()`, `stored_at_utc` idempotency check, global pruning sweep updating `raw_iq_kept: false`, `store.py --standalone`, and fixed §7.2 Row 12 Markdown columns. |
| **D6, D7** (`pipeline_git_commit` fallback & `tool_version`) | **Deferred** | **§6.2, §10** (`TODO #1`) — `pipeline_git_commit` falls back to "nogit"; `tool_version` remains `TODO #1` until checked via `dpkg -l satdump` in Session 23. |

## Round 3 — Independent Review of Stage 2 (`trigger.py`) & Stage 4 (`decode.py`)
### 3.1 Raw Unedited Output (Round 3 Fresh Session)
```text
❯ Act as an independent software engineer who has to implement Stage 2 (trigger.py) and Stage 4 (decode.py) on paper using ONLY pipeline-design/PIPELINE_DESIGN.md. Do not modify any files. List every single ambiguity, missing detail, undefined schema edge case, or concurrency/error-handling gap where you would have to guess during implementation.

I'll read the design document as the sole source of truth, then work through Stage 2 and Stage 4 as an implementer would.

  Read 1 file, listed 1 directory

I read the full design doc (489 lines) and worked through both stages as if writing the code. No files were modified.

Below is everything I would have to guess. References are to pipeline-design/PIPELINE_DESIGN.md sections. I've marked [BLOCKER] where I could not write the function at all, [CONTRADICTION] where two parts of the doc disagree, and [GUESS] where a sane default exists but is unstated.
```

---

Part 1 — Stage 2 (trigger.py)

A. Invocation model — the biggest hole

T1. [BLOCKER] Is trigger.py one-shot-per-pass, one-shot-for-all-passes, or a blocking loop?
§4.2 says it "scans state/inflight_*.json" on startup and "Evaluates SCHEDULED passes in schedule.json" (plural), implying it processes the whole schedule in one run. D1 says there is a separate long-running supervisor.py. §9 Step 6 says the supervisor is built last, "connecting" the stages. Nothing says whether trigger.py returns immediately after evaluating, or sleeps until scheduled_start_utc.

T2. [BLOCKER] What does --pass-dir mean for trigger.py?
§4.1 says every stage accepts --pass-dir <path>, but Stage 2 is the stage that creates the pass directory, and it derives the name from schedule.json's pass_id (§4.2, D6). Does --pass-dir (a) select a single pass to evaluate, (b) override the output root, or (c) get ignored for this stage? Test F1/F3/F5 all run trigger.py without showing the argument.

T3. [BLOCKER] Who launches Stage 3, and how far before AOS does Stage 2 run?
The DAG (§4.1) draws no arrow from TRIGGER to CAPTURE. Stage 3 is "Invoked at scheduled_start_utc" — by whom? If trigger.py launches capture.py, is it Popen (async) or run (blocking)? If blocking, a 1068 s capture blocks evaluation of every other pass. If async, see T8.
The lead time is never specified ("pre-pass device probe", "prior to capture"). This is not cosmetic: sdr_lock.json is written when trigger proceeds (§4.2) and an existing sdr_lock.json makes every other pass SKIPPED (dongle_unavailable, §7.1). A 10-minute lead time would falsely kill the 63 s-gap back-to-back pair at 14:57/15:00 UTC (§3.2 #7/#8).

T4. [BLOCKER] What is the supervisor poll interval / wake policy?
D1 only gives the 6-hourly re-plan cadence. Without a poll interval I cannot bound how late trigger.py can be relative to scheduled_start_utc, which determines whether capture truncation (§4.2 Stage 3) is the normal path or the exception.

T5. [BLOCKER] Who invokes Stages 5 and 6 for a trigger-aborted pass?
§4.2: trigger "writes initial sidecar.json (populating trigger_abort_reason …) so Stages 5–6 archive the SKIPPED outcome". No capture and no decode run, so nothing in the documented chain reaches check.py. Does trigger.py itself subprocess.run check→store? Does it still spawn decode.py (which would take its own skip path, §4.2 Stage 4)? Does the supervisor sweep for unstored pass dirs? Three different architectures; F1/F3 acceptance ("record SKIPPED (dongle_unavailable)") requires one of them.

B. State files, locks, and idempotency

T6. [BLOCKER] state/sdr_lock.json has no schema.
§6.1 lists it as "Hardware SDR lock file" and the inflight file gets an explicit field list — sdr_lock.json gets none. I need at minimum pass_id, pid, acquired_utc to implement T7 and T9, and I'd be inventing them.

T7. [BLOCKER] There is no staleness rule for sdr_lock.json.
Orphan recovery (§4.2, §7.2 #6) is defined only for inflight_*.json ("whose PID is no longer alive"). If capture.py is SIGKILLed by the OOM killer or systemd before its "delete sdr_lock.json immediately before decoding starts" step, the lock is permanent and every subsequent pass forever becomes SKIPPED (dongle_unavailable). The recovery text says it "removes the orphan lock/state files" — ambiguous whether "lock" here means sdr_lock.json, and with no pass_id inside it (T6) trigger cannot tell whether the lock belongs to the dead pass or to a live capture running in another process.

T8. [BLOCKER/CONTRADICTION] Whose PID goes into inflight_<pass_id>.json, and who updates stage?
Stage 2 writes {"pass_id","pid","stage","started_utc","pass_dir"} (§4.2). F5's fixture has "stage": "CAPTURE" (§8.1), so Stage 2 apparently writes a stage it isn't running. If pid is trigger.py's own PID and trigger.py exits after dispatching capture, the next trigger invocation sees a dead PID and marks a currently-recording pass FAILED (supervisor_restarted_mid_pass). If pid is the capture.py child PID, there is a window between writing the file and spawning the child where the PID is unknown. And no stage owns updating stage from CAPTURE→DECODE→CHECK — the §6.2 ownership table assigns inflight updates to nobody and deletion to Stage 6.

T9. [BLOCKER] Existence-check locking is racy and unspecified.
catalogue.lock explicitly uses fcntl.flock (§4.2 Stage 6, §6.1). sdr_lock.json is described only as present/absent. Two trigger invocations (supervisor + a manual CLI run, or the back-to-back pass pair) can both see "absent" and both proceed. Is the create O_CREAT|O_EXCL? Is there an flock on it? Nothing says.

T10. [BLOCKER] How does trigger.py know it has already handled a SCHEDULED pass?
schedule.json is written only by Stage 1 (§4.2, §6.4) and status stays SCHEDULED. Nothing in Stage 2's owned outputs is a "handled" marker. On every loop iteration trigger would re-evaluate the same pass and (for guard failures) re-create passes/<pass_id>/ and overwrite sidecar.json — potentially after Stage 5/6 have already finalized and catalogued it. Candidate markers I'd have to invent: existence of the pass dir, presence of trigger_abort_reason, presence of stored_at_utc, or a new state file.

T11. [CONTRADICTION] Stage 1 "preserves … terminal status" in schedule.json, but no stage writes terminal status there.
§4.2 Stage 1 refresh: "matches existing norad_id within ±300 s … to preserve original pass_id and terminal status". §6.4 only documents SCHEDULED/SKIPPED and the enum is never defined. Either Stage 2 (or 5/6) is supposed to write back into schedule.json — violating the "Stage 1 owns schedule.json" implication and the one-way DAG — or that clause is dead text.

T12. [GUESS] Re-running against an existing passes/<pass_id>/.
Overwrite the sidecar, merge into it, refuse and exit 1, or skip? D6's atomic-write rule covers how to write, not whether.

T13. [GUESS] pass_id vs. directory name after a ±300 s plan refresh.
Plan preserves the original pass_id while aos_utc moves (§4.2 Stage 1). D6 defines the folder as <SATELLITE>_<YYYYMMDDTHHMMSSZ>. So the folder name and sidecar.json["aos_utc"] can legitimately disagree by up to 300 s. I'd use pass_id verbatim, but nothing says so, and nothing says whether scheduled_start_utc must be recomputed from the refreshed aos_utc.

T14. [GUESS] No fsync of the pass directory after creating it / os.replace()ing the sidecar.
fsync is mandated only for the catalogue append (§4.2 Stage 6). For a design whose whole crash story is "atomic files on disk" (§4), the durability requirement for sidecar.json and the directory entry is unstated.

C. Pre-pass guards

T15. [BLOCKER] Guard precedence and multi-failure behaviour.
§4.2 lists clock → missed-window → disk → dongle; §2's EA table lists them in a different order; §5.1 classify_pass accepts exactly one trigger_abort_reason (a scalar). If the dongle is unplugged and the clock is unsynced, which code is recorded? Is it first-fail short-circuit (cheap, but then a failed probe hides a disk problem) or evaluate-all-then-rank? outcome_reasons is a list in §6.2 — may Stage 2 contribute more than one?

T16. [CONTRADICTION] missed_pass_window cannot be expressed through trigger_abort_reason consistently.
§5.1 special-cases it (if trigger_abort_reason == "missed_pass_window": return "FAILED"), so that one works. But supervisor_restarted_mid_pass does not. §7.1 and F5 require outcome FAILED; §5.1 returns SKIPPED for any trigger_abort_reason other than missed_pass_window; and the §5.1 precedence table (row 2) lists supervisor_restarted_mid_pass under "capture_abort_reason set" — a field §6.2 says Stage 3 owns. So to make F5 pass, Stage 2 must write a field it does not own, or classify_pass must be amended. This is a genuine defect, not just an ambiguity.

T17. [BLOCKER] Orphan recovery when the pass dir/sidecar don't exist.
If the crash happened between writing inflight_<pass_id>.json and writing sidecar.json (or the dir was never created), there is nothing for Stages 5–6 to update. Does trigger synthesize a full sidecar from schedule.json (which may no longer contain that pass after a refresh — the inflight file carries only 5 fields, no aos_utc/satellite/norad_id)? With a dropped schedule entry I cannot reconstruct satellite, norad_id, aos_utc, max_elevation_deg for the catalogue record (§6.5 requires all of them).

T18. [BLOCKER] missed_pass_window anchor is specified two ways.
§7.1: "started after predicted LOS (or scheduled_stop_utc)". These differ by post_los_margin_s (60 s). §4.2 Stage 3 uses scheduled_stop_utc. Which does Stage 2 use? And for the in-between case (scheduled_start_utc < now < scheduled_stop_utc), is there a minimum useful remainder below which trigger should not bother starting a capture? Stage 3 will happily record a 2-second file and then flag capture_incomplete → FAILED, when missed_pass_window was arguably the truth.

T19. [GUESS] missed_pass_window scope and idempotency.
Does trigger retro-mark every past SCHEDULED pass in the horizon on each run, or only ones it has evidence it was supposed to run? With a 24-hour schedule and a host that was off for 12 hours, the first trigger run creates N pass directories. There is no "already reported missed" marker (see T10).

T20. [BLOCKER] timedatectl parsing is unspecified and locale-fragile.
§2 EA-4 / §7.1 quote the human string System clock synchronized: no from timedatectl status. I would use timedatectl show -p NTPSynchronized --value, but that's my invention. Undefined: the exact command, timeout, behaviour when timedatectl is absent/non-systemd, non-zero exit, or LANG is not C (output translated). Fail-open or fail-closed?

T21. [CONTRADICTION] --now-utc vs. the clock-sync guard.
--now-utc exists "for deterministic timestamp injection" (§4.1). If the operator injects a time, is the timedatectl guard still enforced? Enforcing it makes tests depend on host NTP state; skipping it silently disables a safety guard. Also the clock guard logically precedes everything, yet missed_pass_window is computed from the very clock just declared untrustworthy.

T22. [BLOCKER] Dongle probe semantics.
"rtl_test -t or equivalent" (EA-2, §7.2 #1). Undefined: (a) the exact command and its timeout — rtl_test can run indefinitely in some modes; (b) whether exit code alone suffices or stdout must be parsed for "No supported devices found" / usb_claim_interface error -6; (c) behaviour if rtl_test is not installed (SatDump doesn't require it); (d) the settle delay — the probe claims the USB device, and satdump record runs moments later; no cooldown is specified, so the guard can itself cause the usb_claim_interface busy error it's checking for; (e) whether the probe is skipped when --capture-cmd-override will be used (Test F4).

T23. [BLOCKER/CONTRADICTION] Does Stage 2 prune expired IQ files?
§7.2 #5: "Triggers immediate emergency cleanup of expired IQ files; re-checks disk". §7.1 insufficient_disk_space: "… after pruning expired IQ". But §4.2's Stage 2 description never mentions pruning, and §6.2 gives raw_iq_kept to Stage 6. So either Stage 2 deletes files whose bookkeeping field it may not write (leaving raw_iq_kept: true for deleted files), or the two failure-table rows are wrong. If it does prune, does it take catalogue.lock? Does it reuse store.py's sweep (a backwards call in a "strict one-way DAG, no stage invokes an earlier stage")?

T24. [BLOCKER] Which filesystem/path is measured, and free vs. available?
shutil.disk_usage() (§7.2 #5) on base_dir, passes_dir, or the pass dir? More importantly, shutil.disk_usage().free is f_bfree (includes the root-reserved 5%), while the doc's own measurement is df's Available = f_bavail (§3.1: "Available 235G"). On a 293 G filesystem that's a ~14 GiB discrepancy — larger than min_free_safety_gib (10.0). The guard formula's intent is ambiguous.

T25. [GUESS] --min-free-gib <float> semantics.
Does it replace min_free_safety_gib inside the formula 2*expected_iq_bytes + X*1024³, or replace the entire required-free value? F3 (--min-free-gib 500 vs. 235 GiB available) passes either way, so the test does not disambiguate it.

T26. [GUESS] expected_iq_bytes: copy or recompute?
It exists in schedule.json (§6.4) and Stage 2 owns checks.expected_iq_bytes (§6.2). Recomputing as scheduled_duration_s * sample_rate_hz * 4 reproduces the example (1068 × 4,096,000 = 4,374,528,000 ✓), but if config["sdr"]["sample_rate_hz"] changed since planning, the schedule value and the recomputed value disagree and nothing states which wins. Same question for frequency_hz (present in both schedule.json and config["satellites"][]).

D. Sidecar / schedule schema edge cases

T27. [BLOCKER] state/schedule.json as printed in §6.4 is not valid JSON.
It opens with { { and has a trailing extra }. I cannot write a parser against the normative example without guessing the intended nesting.

T28. [BLOCKER] The exact initial key set of sidecar.json is not specified.
§6.2 says fields of non-executed stages are "explicitly set to null", and the only key list is the fully-populated CAPTURED example. Must Stage 2 pre-create all 14 checks.* subkeys as null? What about outcome / outcome_reasons (null or "PENDING" / [])? raw_iq_path, raw_iq_kept, raw_iq_delete_after_utc are Stage 5-owned but raw_iq_path is fully known at trigger time. Acceptance criterion §8.2 #2 audits "all executed schema fields populated", so the key set is contractual and it isn't written down.

T29. [BLOCKER] Nested-merge semantics of the atomic read–merge–write rule.
§6.2 says each stage merges "only its owned keys". For the nested checks object: does a stage replace checks wholesale (destroying other stages' subkeys) or merge key-by-key? Stage 2 owns checks.expected_iq_bytes, Stage 3 owns checks.iq_file_bytes, Stage 5 owns "remaining checks.*" — three writers into one object, with no stated merge depth.

T30. [BLOCKER] No lock protects sidecar.json.
The read–merge–write rule is asserted to be safe, but read-modify-write without a lock is a classic lost update. Concretely: Stage 6's global sweep over passes/*/sidecar.json sets raw_iq_kept: false on other passes while those passes' own check.py/decode.py are mid-merge. Only catalogue.lock exists (§6.1). I'd have to invent a per-pass lock.

T31. [GUESS] pipeline_git_commit.
"falls back to "nogit" outside a Git repository" (§6.2). Undefined: the command (git rev-parse --short HEAD?), the cwd (install dir vs. base_dir vs. process cwd), the timeout, whether a dirty tree is flagged, and the behaviour when the git binary is missing entirely (vs. "not a repo").

T32. [GUESS] Timestamp format strictness.
Everything is YYYY-MM-DDTHH:MM:SSZ with whole seconds. Undefined: whether --now-utc must accept offsets/fractional seconds, whether outputs are truncated or rounded, and whether aos_duration_s/scheduled_duration_s are ints or floats (examples show ints; recorded_duration_s: 1067 int, but Stage 3 measures wall-clock).

T33. [GUESS] Behaviour when schedule.json is missing, empty, or has a different schema_version.
§4.1's exit-code contract covers "corrupt configuration files" → exit 1. A missing schedule.json on first boot (before plan.py has ever run) is normal, not an error — but that isn't stated. Unknown schema_version handling is undefined everywhere.

T34. [GUESS] Logging details.
The [STAGE] token for this stage is never shown (examples only show [CAPTURE]); I'd use [TRIGGER]. The [LEVEL] vocabulary is never enumerated (§7.2 uses both ERROR and "warning"). Nothing specifies that concurrent O_APPEND writers must keep lines under PIPE_BUF to stay atomic, and there is no log-rotation policy for an unbounded-lifetime service.

T35. [GUESS] Is there a guard against two trigger.py instances at all?
Nothing (no PID file, no flock on the supervisor) prevents the systemd service and a manual CLI invocation from racing — which is exactly what Tests F1/F3/F5 ask an operator to do on a live install.

---

Part 2 — Stage 4 (decode.py)

E. Invocation and lifecycle

D1. [BLOCKER] Who dispatches decode.py, with what argv?
§4.2: "Dispatched as an asynchronous background worker (subprocess.Popen) so the supervisor loop is never blocked". The dispatcher is never named. Candidates: capture.py (hinted by "deletes state/sdr_lock.json immediately before decoding starts", which implies capture knows about decode), or the supervisor. For trigger-aborted passes neither ever runs (see T5).

D2. [BLOCKER] There is no decode timeout.
Stage 3 gets an explicit effective_duration_s + 30 s deadline with SIGTERM→5 s→SIGKILL (§4.2, §7.2 #4). Stage 4 gets nothing. A hung satdump noaa_apt baseband leaves inflight_<pass_id>.json forever (only Stage 6 deletes it), the pass never reaches the catalogue, and the .cs16 is never pruned. There's also no reason code for it — decoder_error is defined as "exited non-zero … or missing files" (§7.1), not "hung".

D3. [BLOCKER] Process-group / systemd interaction.
D1 mandates systemd Restart=always. With the default KillMode=control-group, restarting or stopping the supervisor SIGTERMs every descendant — including a detached background decode. Nothing says whether decode.py must setsid() to survive, or conversely must die cleanly. And if it is detached, nobody reaps it and the exit status is lost.

D4. [BLOCKER] Does decode.py chain into check.py (and store.py), or does something poll?
"hands off directly to Stage 5" (§4.2) and "Stage 5 … runs for every post-trigger pass" describe the what, never the how. If decode chains synchronously, the "async worker" is really the entire tail of the pipeline running detached. If something polls, no scan interval, no "needs-check" marker, and no queue is defined.

D5. [GUESS] Error propagation from the chained stages.
If check.py exits 1 (unhandled exception per §4.1), does decode.py retry, log and exit 0, or exit 1 itself? Nothing says, and decode.py's own exit code is not consumed by anyone identified.

D6. [BLOCKER] Concurrency limit for decodes.
Five passes/day can bunch up (the 14:57/15:00 pair, §3.2). Nothing caps the number of simultaneous satdump decodes, and nothing specifies nice/ionice — while TODO #2 explicitly acknowledges that decode CPU/NVMe contention against a live 4.096 MB/s capture is unmeasured. I'd have to invent a serialization queue (a decode lock) that the design does not mention.

D7. [GUESS] SIGTERM handling inside decode.py.
On shutdown, should it kill its satdump child and write decode_abort_reason? Which code? None of the §7.1 codes fits a deliberate cancellation.

D8. [GUESS] No --standalone mode for decode.py, unlike check.py and store.py (§4.1). Combined with §8.1 #3 marking IQ replay BLOCKED (no NOAA APT baseband sample exists), there is no specified way to exercise this stage at all before Session 23/24.

F. The SatDump command itself

D9. [BLOCKER] The decode command is given only with an ellipsis.
D5: satdump noaa_apt baseband ... --samplerate 1.024e6 --baseband_format cs16. The only full form is the decode_command string in the §6.2 example:
satdump noaa_apt baseband <in>.cs16 <outdir> --samplerate 1.024e6 --baseband_format cs16.
Unverified, unlike the Stage 3 record command which §1.3 explicitly validated against satdump_evidence.txt. §1.3 item 2 proves only that "satdump noaa_apt baseband" was run, not the argument order.

D10. [GUESS] Numeric formatting of --samplerate.
The sidecar hardcodes the literal 1.024e6, but the value I hold is sidecar["sample_rate_hz"] = 1024000 (an int). Does SatDump accept 1024000? Do I format f"{hz/1e6}e6"? If the config is ever set to, say, 2,048,000 the naive format produces 2.048e6 — fine — but 250,000 produces 0.25e6. Unspecified.

D11. [BLOCKER] Where does SatDump actually write the products?
The design assumes products/APT-A.png, products/APT-B.png, products/dataset.json sit directly in the output directory. The one real artifact cited in the doc lives in a SatDump-named directory 2026-09-04_07-35_noaa_apt_137.912 MHz/ (§8.1 #3). Whether satdump noaa_apt baseband <in> products/ writes flat into products/ or creates a nested run-named folder determines whether Stage 5 (products/APT-A.png) finds anything at all. No glob/discovery rule is given, and no "move/flatten" step is specified.

D12. [GUESS] Does decode.py create products/? And what happens if it already exists with stale output from a previous attempt — wipe, leave, or decode into a sibling? D4's "failed decodes can be replayed" implies re-runs are expected, so this matters.

D13. [GUESS] pipeline_id is in the config but never used.
config["satellites"][].pipeline_id = "noaa_apt" (§6.3). Should the command use that value or the literal noaa_apt from D5? If it's config-driven, Stage 4 must look up the satellite row by norad_id/name — and must handle the row being absent.

D14. [BLOCKER/known-open] Should a start timestamp be passed to SatDump?
TODO #1 states it is unverified whether offline .cs16 decoding yields a real timestamp or -1.0. If -1.0, every real pass lands in Stage 5's "Plan B fallback" path, and dataset_timestamp_fallback becomes the norm rather than an exception. SatDump has timestamp-hint options; whether Stage 4 should supply actual_start_utc as one is exactly the unresolved question, and it changes the command I write.

D15. [GUESS] Working directory / path form.
The example capture_command and decode_command use repo-relative paths (passes/...). Relative to what cwd does the detached background worker run? Absolute paths would be safer but would not reproduce the documented decode_command string.

D16. [GUESS] decode_command serialization and quoting.
Stored as a single shell-like string in §6.2, but built from a Popen argv list. Quoting rules for paths containing spaces are undefined — and the one reference dataset path in the doc (<USER_HOME>/live_output/2026-09-04_07-35_noaa_apt_137.912 MHz/) contains spaces.

G. Skip path and abort semantics

D17. [BLOCKER] The skip condition omits the missing-file and trigger-abort cases.
§4.2: "If capture_abort_reason is non-null or raw_baseband.cs16 is 0 bytes, skips SatDump". For a trigger-aborted pass, capture_abort_reason is null and raw_baseband.cs16 does not exist — which is neither condition. Literal implementation would invoke SatDump on a nonexistent input and set decode_abort_reason = "decoder_error", which §5.1 precedence 1 happens to mask — but it would also write a misleading decoder_error into the sidecar and the log for a clean SKIPPED pass. trigger_abort_reason is not even listed among Stage 4's input fields (§4.2 input column), though it is exactly the field that should gate the skip.

D18. [GUESS] What does the skip path write?
Are decode_started_utc / decode_ended_utc left null, or stamped? Is decode_command null or a note? Is tool_version null? I'd leave all four null so classify_pass falls through to the earlier abort reason, but nothing states it, and §8.2 #2 audits null-vs-populated.

D19. [CONTRADICTION] The skip rule makes failure mode #9's DEGRADED path partially unreachable.
§7.2 #9 promises: "keeps partial decoded PNG and marks DEGRADED if 0.30 <= line_ratio < 0.80" for USB sample drops. But Stage 3 sets capture_abort_reason = "capture_incomplete" whenever iq_file_bytes < 0.50 * expected_iq_bytes, and Stage 4 then skips decoding entirely — so a 40%-complete capture never produces a PNG and can only be FAILED (capture_incomplete), never DEGRADED. This also contradicts D4's stated rationale ("failed decodes can be replayed"): the truncated file is kept for 168 h but the pipeline will never decode it.

D20. [GUESS] Should Stage 4 validate baseband_format / sample_rate_hz before decoding?
D5 forbids a "silent .cu8 fallback". If sidecar["baseband_format"] != "cs16", does Stage 4 abort, and under which reason code? decoder_error is the only plausible fit and it doesn't really describe it.

D21. [GUESS] Overlap between Stage 4's and Stage 5's file checks.
Stage 4 sets decoder_error on "missing APT-A.png / dataset.json" (§4.2). Stage 5 independently computes files_invalid from "APT-A.png / APT-B.png <= 1000 B" (§5.1, §7.1). So: does Stage 4 check APT-B.png at all? Does it check sizes or only existence? Does it validate that dataset.json parses (§7.1 says "missing/corrupt")? Duplicated, inconsistently scoped logic.

D22. [GUESS] "Corrupt dataset.json" is never defined. Unparseable JSON? Missing satellite/timestamp keys? Wrong types (timestamp as a string)? timestamp is -1.0 (float) in one case and 1788507327.0 in another — is an integer acceptable? Stage 5 does arithmetic on it.

H. Sidecar writes, timestamps, logs

D23. [BLOCKER] tool_version is unobtainable yet mandatory.
Stage 4 owns tool_version (§6.2). TODO #1 records that satdump --version prints the usage banner instead of a version, and the example sidecar carries the literal "TODO_SATDUMP_VERSION". Meanwhile §8.2 #2 requires "no TODO strings" in the accepted pass. So I must invent a discovery method (dpkg -l satdump? parse the SatDump banner out of decode.log?) or write null/"unknown" — and null is supposed to mean "stage did not execute".

D24. [GUESS] Are decode_started_utc/decode_ended_utc stamped around the subprocess, and what does --now-utc mean here?
If --now-utc is injected into a stage whose runtime is ~32 s (§6.2 example), does the injected value apply to both timestamps (yielding a zero-length decode), or only the start?

D25. [GUESS] When does Stage 4 write to the sidecar — once at the end, or twice?
Writing decode_started_utc before launching costs an extra atomic write but is the only way a crashed decode leaves evidence. Writing once at the end means a killed decode (D3) leaves decode_started_utc: null and the pass indistinguishable from "never decoded".

D26. [GUESS] decode.log write mode and size.
"Raw merged stdout/stderr" (§4.1). Truncate or append on replay? SatDump emits continuous progress output; no size cap, rotation, or line-buffering requirement is given, and the Popen pipe must be drained concurrently or the child will block on a full pipe — unstated. Also unstated: whether Stage 4 additionally writes [DECODE] lines to logs/pipeline.log (the format section implies all stages do, but Stage 4's row never says so).

D27. [CONTRADICTION/BLOCKER] Stage 4's input filename is not reliably derivable.
Stage 3 says it writes raw_baseband.cs16.tmp → promotes to raw_baseband.cs16, but the capture_command in §6.2 passes satdump record passes/<id>/raw_baseband (no .tmp), and §1.3 documents that satdump record takes an extension-less output path and appends the format extension itself. So the on-disk name during capture is probably raw_baseband.cs16, not raw_baseband.cs16.tmp, and the promotion step as written would either be a no-op or produce raw_baseband.cs16.tmp.cs16. Stage 4 keys entirely off that filename, and Stage 6 prunes ".cs16 (and orphaned .tmp)" files. I'd have to guess the real name, and guessing wrong means decode never finds its input.

---

Part 3 — Questions I would need answered before writing a line of code

Ranked by how much code they block:

1. T1/T3/D1/D4 — Draw the actual process tree: who spawns trigger.py, capture.py, decode.py, check.py, store.py; which calls are blocking; what the lead time and poll interval are. Six of my blockers collapse once this is one diagram.
2. T6/T7/T9 — Give sdr_lock.json a schema (pass_id, pid, acquired_utc), a locking primitive (O_EXCL or flock), and a staleness rule. Without it, one SIGKILL bricks the station permanently.
3. T8/T16 — Fix the inflight PID semantics, and decide how supervisor_restarted_mid_pass reaches FAILED given classify_pass maps non-missed_pass_window trigger reasons to SKIPPED. Test F5 cannot pass as specified.
4. T10 — Define the "already handled" marker for a SCHEDULED pass, or trigger will re-process passes on every loop iteration.
5. D2/D6 — Give Stage 4 a timeout, a reason code for it, and a concurrency cap.
6. D11/D27 — Pin the exact on-disk input filename and the exact product output paths (flat vs. nested).
7. T23/T24 — Decide whether Stage 2 prunes, and settle f_bfree vs f_bavail.
8. T28/T29/T30 — Publish the canonical initial sidecar key set, the nested-merge depth for checks, and a per-pass sidecar lock.
9. T27 — Fix the malformed schedule.json example in §6.4.
10. D14/D23 — Resolve TODO #1 (timestamp hint + version discovery); both are on Stage 4's critical path and one of them conflicts with acceptance criterion §8.2 #2.

What I could implement unambiguously: the guard formula for disk space, the 2 lines/s→expected_iq_bytes arithmetic, the reason-code vocabulary, the exit-code contract, the log line format, the .tmp+os.replace() write pattern, the pass-folder naming convention, and the classify_pass precedence (as a pure function). The data contracts are in good shape; the process model, locking, and idempotency are where I'd be inventing the design rather than implementing it.

### 3.2 Disposition Table (Round 3)
| Finding | Decision | Section Updated & Resolution |
| :--- | :--- | :--- |
| **T1–T5, D1, D3, D4** (Process tree, poll interval, lead time, detached worker chaining) | **Accepted** | **§4.1, §4.2** (`Stages 2–4`), **§6.3** — Defined `supervisor_poll_interval_s: 10`, `pre_pass_lead_s: 30`, `trigger.py` spawning `capture.py` via `Popen`, and `capture.py` spawning detached (`start_new_session=True`) `decode.py` -> `check.py` -> `store.py` (with `trigger.py` running `check.py` -> `store.py` synchronously on trigger aborts). |
| **T6, T7, T8, T9, T10** (`sdr_lock.json` schema, dead-PID staleness rule, `inflight_<pass_id>.json` PID, idempotency marker) | **Accepted** | **§4.2** (`Stage 2`), **§6.1** — Defined `state/sdr_lock.json` schema (`{"pass_id", "pid", ""acquired_utc""}`) with `O_CREAT |
| **T11–T15, T17–T22, T24–T27, T31–T35** (Guard precedence, `timedatectl show`, `os.statvfs f_bavail`, `schedule.json` braces) | **Accepted** | **§4.2** (`Stage 2`), **§6.4** — Specified `os.statvfs(base_dir)` (`f_bavail * f_frsize`), deterministic guard order, and valid single-brace JSON in §6.4. |
| **T16** (`supervisor_restarted_mid_pass` mapped to `SKIPPED` in `classify_pass`) | **Accepted** | **§5.1** — Updated `classify_pass()` to return `"FAILED"` when `trigger_abort_reason in {""missed_pass_window"", ""supervisor_restarted_mid_pass""}`. |
| **T23** (`Stage 2` emergency pruning vs. Stage 6 ownership) | **Accepted** | **§4.2** (`Stage 2`), **§7.2** (`Row 5`) — `Stage 2` invokes `store.py --prune-only` for emergency cleanup so `raw_iq_kept: false` is updated under Stage 6 ownership. |
| **T28, T29, T30** (Initial `sidecar.json` keys, 1-level deep merge on `checks`, per-pass `.sidecar.lock`) | **Accepted** | **§6.1, §6.2** — Added `passes/<pass_id>/.sidecar.lock` (`fcntl.flock`) and specified 1-level deep merge on `checks` with all keys initialized to `null` at Stage 2. |
| **D2, D6** (Stage 4 timeout & concurrency cap) | **Accepted** | **§4.2** (`Stage 4`), **§6.1, §6.3** — Added `decode_timeout_s: 300` and `max_concurrent_decodes: 1` serialized via `fcntl.flock(state/decode.lock)`. |
| **D11, D27** (SatDump flat output directory & `satdump record` extension-less prefix) | **Accepted** | **§4.2** (`Stages 3–4`), `satdump_evidence.txt` (**§4–5**) — Specified prefix `raw_baseband_tmp` producing `raw_baseband_tmp.cs16` before `os.replace()` to `raw_baseband.cs16`; confirmed `satdump noaa_apt baseband` writes flat into `products/`. |
| **D17, D18, D19** (Stage 4 skip on `trigger_abort_reason` & Failure Row 9 `>= 50%` IQ partial decode) | **Accepted** | **§4.2** (`Stage 4`), **§7.2** (`Row 9`) — Updated Stage 4 skip condition to include `trigger_abort_reason is not None` and clarified Row 9 `DEGRADED` path applies when `>= 50%` IQ was captured and decoded. |
| **D14, D23** (Offline timestamp hint & tool_version discovery) | **Deferred** | **§4.2** (`Stage 5`), **§10** (`TODO #1`) — Stage 5 implements Plan B timestamp fallback (`actual_start_utc`) when `dataset.json["timestamp"] == -1.0`; `dpkg -l satdump` version string and offline timestamp behaviour remain in `TODO #1` for Session 23 verification. |

---

## Round 4 — Instructor Review & Resolution of Live-vs.-Offline Metadata Risk

### 4.1 Response to Review Question: Why a Metadata-Based Noise Check Is Unsafe Across Live vs. Offline Decodes

In Round 3, `satdump_evidence.txt` compared `dataset.json` from a **live decode** of a real pass (`2026-09-04`, which wrote `"satellite": "NOAA-18"` and `"timestamp": 1788507327.0`) against an **offline baseband decode** of 120 s off-pass RF noise (which wrote `"satellite": "NOAA"` and `"timestamp": -1.0`). Using `(not sat_match) and (not ts_valid)` to classify noise is unsafe for two reasons:

1. **Asymmetric Experimental Conditions (Live vs. Offline):** A live SatDump session receives the active pass context, whereas `satdump noaa_apt baseband` decodes a raw `.cs16` file offline without frequency or satellite parameters (`Could not get satellite number from parameters or filename!`). When we recorded and decoded a **real** `NOAA-18` pass offline (`2026-11-17`, Max El `57.6°`, `1044 s`, `satdump_evidence.txt` §6), SatDump wrote the exact same `"satellite": "NOAA"` and `"timestamp": -1.0` metadata as the 120 s off-pass noise recording. Thus, treating `("NOAA", -1.0)` as noise would misclassify **every valid offline pass as `FAILED`** and block Plan B's timestamp fallback from ever running.
2. **Evidence Must Be Measured Under Identical Conditions:** A decision rule separating signal from noise is only valid when both classes are evaluated through the same offline decode pipeline. While v1 introduces an upper pixel-std ceiling (`max_pixel_std = 30.0` $\rightarrow$ `FAILED` with `noise_like_image`) rather than relying on metadata, our real offline pass measurement (`8bit_std = 45.50` due to SatDump's uncalibrated auto-white-balance, vs. `45.73` on 120 s noise and `13.74` on the 2026-09-04 live pass) confirms that `max_pixel_std` must be calibrated empirically across 10+ passes in Session 24 (`TODO #1`), with 168 h raw IQ retention protecting every `FAILED` pass against data loss.

### 4.2 Disposition Table (Round 4)

| Finding | Decision | Section Updated & Resolution |
| :--- | :---: | :--- |
| **§2.1** (Plan B blocked when offline decode emits generic `"NOAA"`) | **Accepted** | **§4.1 (`Stage 5`), §6.2** — Updated `dataset_satellite_match` to accept digit-free prefixes (`"NOAA"` matching `"NOAA19"`, setting `dataset_satellite_generic: true`) and triggered Plan B timestamp fallback whenever `timestamp == -1.0` on an offline decode regardless of satellite match. |
| **§2.2** (Noise detection via metadata unsafe across live vs. offline) | **Accepted** | **§2 (`EA-1`), §5 (`D7`), §5.1, §6.3, §7.1, §7.2 (`Row 7`), §8.1 (`Test F6`)** — Replaced metadata-based noise detection with `image_pixel_std > max_pixel_std` (`30.0`) emitting `FAILED` (`noise_like_image`), verified across all 6 fault tests. |
| **§2.3** (Markdown link in `tle.url`, typo in Test F2, missing `--expected-lines 3085` in Step 2 & §8.1 #3) | **Accepted** | **§6.3, §8.1 (`Test 3`, `Test F2`), §9 (`Step 2`)** — Cleaned `tle.url` (and updated to Celestrak `CATNR={norad_id}` template after `GROUP=noaa` returned invalid query), fixed `must must` / `..` typo in Test F2, and set `--expected-lines 3085` in both §8.1 #3 and §9 Step 2. |
| **§4.1** (Offline decode of real pass in `satdump_evidence.txt` & `max_pixel_std` calibration) | **Accepted / Tracked** | **§1.3, §10 (`TODO #1`, `TODO #3`), `satdump_evidence.txt` (§6)** — Recorded real offline `NOAA-18` pass (`"satellite": "NOAA"`, `"timestamp": -1.0`, `8bit_std = 45.50`) in `satdump_evidence.txt` §6, confirmed `SatDump v1.2.2` and `skyfield-1.55`, and tracked `max_pixel_std` calibration in Session 24. |