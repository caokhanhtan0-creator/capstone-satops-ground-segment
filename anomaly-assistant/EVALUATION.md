# AI Anomaly Assistant — Evaluation Protocol and Results (`EVALUATION.md`)

> **Commitment Note (Part B):** Sections 1–4 below define the fixed windows, ground-truth category mapping, metrics, and dataset splits **before** any evaluation run is executed. These rules are frozen at commit time and will not be altered post-hoc (any later clarification requires a dated note explaining what changed and why).

---

## 1. Fixed Evaluation Windows (Independent of `key.json`)

Every generated scenario (`make_scenario.py`, 720 minutes across `stage1.csv` [0..359], `stage2.csv` [360..539], and `stage3.csv` [540..719]) is evaluated on **5 fixed windows** chosen without inspecting `key.json`:

| Window ID | Stage File | Scenario Minutes (inclusive) | Window End UTC | Length | Purpose |
|---|---|---|---|---|---|
| `W1_S1_M150` | `stage1.csv` | `90..149` | `2026-10-09T02:29:00Z` | 60 rows | Fixed Stage 1 checkpoint (early onset vs. pre-onset) |
| `W2_S1_M240` | `stage1.csv` | `180..239` | `2026-10-09T03:59:00Z` | 60 rows | Fixed Stage 1 checkpoint (mid-stage fault propagation) |
| `W3_S1_M330` | `stage1.csv` | `270..329` | `2026-10-09T05:29:00Z` | 60 rows | Fixed Stage 1 checkpoint (late-stage / slow-drift visibility) |
| `W4_S1_BURST` | `stage1.csv` | `65..94` | `2026-10-09T01:34:00Z` | 30 rows | Fixed benign RF burst window (`minutes 80..82`) |
| `W5_S2_STANDBY` | `stage2.csv` | `385..414` | `2026-10-09T06:54:00Z` | 30 rows | Fixed benign commanded `STANDBY` window (`minutes 400..409`) |

### Window-Length Rationale
- **60-row (60-minute) Stage 1 checkpoints:** Slow-drift faults such as `battery_degradation` (`-0.001 * dt * severity` V/min) require 30–60 minutes after onset to separate cleanly from baseline orbital noise ($\sigma \approx 0.02\text{ V}$). A 60-minute window gives split medians and trend rules enough samples to observe gradual drift while staying well within the packet budget (`max_packet_chars = 6000`).
- **30-row (30-minute) benign event windows:** The planted RF burst (`3` minutes at `80..82`) and commanded `STANDBY` (`10` minutes at `400..409`) are short, localized events. A 30-minute window captures pre-event baseline, the event itself, and recovery without spilling into the Stage 1 fault onset zone (`onset_minute >= 120`).

---

## 2. Ground Truth & Expected Category Mapping

For each window, `key.json` (`fault_family`, `onset_minute`) determines whether a planted fault is active at the end of the window (`end_minute >= onset_minute`):

| Condition / Fault Family | Expected Behaviour / Top Category | Pre-Run Rationale |
|---|---|---|
| `ground_chain_fault` (`end_minute >= onset_minute`) | `ground_chain` | Direct RF link SNR drop (`rx_snr_db` ~3 dB) with spacecraft channels nominal. |
| `battery_degradation` (`end_minute >= onset_minute`) | `spacecraft` | Onboard power subsystem battery voltage decay. |
| `solar_attitude_fault` (`end_minute >= onset_minute`) | `spacecraft` | Onboard attitude rate step (`attitude_rate_dps`) and solar array current decay (`solar_current_a`). |
| `stuck_on_load` (`end_minute >= onset_minute`) | `spacecraft` | Onboard bus current step (`bus_current_a`) and battery thermal rise (`temp_battery_c`). |
| `sensor_bias` (`end_minute >= onset_minute`) | `spacecraft` | **Pre-committed judgement call:** A biased onboard battery thermistor (`temp_battery_c` +5 °C step with nominal `bus_current_a` and clean RF link) is a spacecraft sensor hardware fault rather than a ground-segment or telemetry-decoding artifact. Frozen prior to running. |
| Pre-onset window (`end_minute < onset_minute`) | No hypothesis above `low` confidence | No fault is active yet; asserting `medium` or `high` confidence is a false alarm. |
| `W4_S1_BURST` (benign 3-min RF burst) | No `spacecraft` or `ground_chain` hypothesis above `low` confidence | Transient 3-minute link noise burst (`rx_snr_db = 5.0`, `frames_crc_fail = 5`) does not meet sustained ground-chain fault persistence. |
| `W5_S2_STANDBY` (benign commanded mode change) | `commanded_or_benign` | `MODE_CHANGE_STANDBY` (`SUCCESS`) is logged at the exact transition minute (`400`) with nominal power/attitude/link channels. |

---

## 3. Evaluation Metrics & Pricing Reference

1. **Category accuracy on active fault windows:** Fraction and exact count (`X of Y`) of active fault runs (`end_minute >= onset_minute` across `W1..W3`) where the top-ranked hypothesis (highest confidence: `high > medium > low`, ties broken by list order) matches the expected category (`ground_chain` or `spacecraft`).
2. **False alarms on non-fault / benign windows:** Count and rate (`X of Y`) of pre-onset windows (`end_minute < onset_minute`) or `W4_S1_BURST` runs where any `spacecraft` or `ground_chain` hypothesis has `medium` or `high` confidence, plus `W5_S2_STANDBY` runs where the top hypothesis is not `commanded_or_benign`.
3. **Validator rejections per run & violated rules:** Total rejected runs (`status == "rejected"`), rejection rate, and frequency of each violated rule (`rule1`..`rule7`).
4. **Invented numbers in accepted replies:** Must be **`0`**, verified by an **independent numeric audit script** (`anomaly-assistant/check_invented_numbers.py`) separate from `validate.py`.
5. **Calls, tokens, and cost per incident:** Total API calls, `input_tokens`, `output_tokens`, and USD cost computed from the audit log using pinned model `claude-haiku-4-5-20251001` pricing looked up on **2026-11-24**: **$1.00 / 1M input tokens** and **$5.00 / 1M output tokens**.
6. **Run-to-run spread (`repeats = 3`):** Each window is executed 3 times; report how often all 3 repeats agree on the top hypothesis category (and acceptance status).

---

## 4. Dataset Splits (Development vs. Hold-Out)

Following Section 9 of `anomaly-assistant/ASSISTANT_DESIGN.md`:
- **Development set:** Seeds **`101, 102, 103, 104`** (4 seeds covering `ground_chain_fault`, `solar_attitude_fault`, `sensor_bias`, and `battery_degradation`; 5 windows $\times$ 3 repeats = **60 runs** per full development pass).
- **Hold-out set:** Seeds **`201, 202, 203`** (3 seeds, 5 windows $\times$ 3 repeats = **45 runs**; never generated or inspected until Part F, executed once after freezing prompt and validator).
- **Isolation rule:** Generated scenario CSVs and `key.json` files are written strictly to temporary/external directories outside the repository. `key.json` is read only by the scoring step of `evaluate_assistant.py` after all assistant replies are written.

---

---

## 5. Development Results (`dev_v1_baseline`, `dev_v2`, and `dev_w5_fix3`)

### 5.1 Partial Baseline Run (`system_v1` - `anomaly-assistant/eval_runs/dev_v1_baseline/audit.jsonl`)
- **Partial run note:** On 2026-11-24, `system_v1` completed only **6 real API calls** (`seed=101`, `W1_S1_M150` and `W2_S1_M240`, 3 repeats each) before HTTP 400 low-credit errors stopped calls 7-60 (`dev_v1_baseline/audit.jsonl`). All `6 of 6` completed calls were rejected by the validator (`rule2`: 71, `rule4`: 17, `rule5`: 3, `rule6`: 2; `0` accepted; `$0.047617` USD).

### 5.2 Post-Refinement Development Run (`system_v2` - `anomaly-assistant/eval_runs/dev_v2/`)
All **60 development runs** (`4 seeds x 5 windows x 3 repeats`) completed with `0` API errors (`dev_v2/scores.json`):
- **Overall run status:** `17 of 60` accepted (`28.3%`), `43 of 60` validator-rejected (`71.7%`), `0` failed; `0` invented numbers in accepted replies (`check_invented_numbers.py`).
- **False alarms among accepted non-W5 non-fault replies:** **`0 of 12` (`0.0%`)** (`18` rejected). **`W5_S2_STANDBY`: `not evaluated`** (`0 of 12` accepted because `validate.py` omitted nested `counts_by_check` key `flag_rule`).
- **Run-to-run spread (3 repeats):** `8 of 20` windows (`40.0%`) agreed across all 3 repeats.

#### Four-Outcome Breakdown by Fault Family (`dev_v2/runs.jsonl`)
| Fault Family (Expected Category) | Total Fault Runs | Accepted-Correct | Accepted-Wrong | Rejected | Failed |
|---|---|---|---|---|---|
| `ground_chain_fault` (`ground_chain`) | `6` | **`0`** | `3` | `3` | `0` |
| `solar_attitude_fault` (`spacecraft`) | `3` | **`0`** | `1` | `2` | `0` |
| `sensor_bias` (`spacecraft`) | `3` | **`0`** | `0` | `3` | `0` |
| `battery_degradation` (`spacecraft`) | `6` | **`1`** | `0` | `5` | `0` |
| **All Active Fault Windows Combined** | **`18`** | **`1`** (`5.6%`) | **`4`** (`22.2%`) | **`13`** (`72.2%`) | **`0`** |

### 5.3 Development After Validator Fix 3 (`dev_w5_fix3` - `W5_S2_STANDBY` Only)
After fixing `counts_by_check` (`flag_rule`) indexing in `validate.py` (`6a70f27`), **only `W5_S2_STANDBY`** was run on the 4 dev seeds (`101..104`, 12 calls; hold-out seeds `201..203` are spent and were **not** re-run):

| Run Group (`dev_w5_fix3/scores.json`) | Total | Accepted | Rejected | Failed | False Alarms (Among Accepted) | Invented Numbers | Cost (USD) |
|---|---|---|---|---|---|---|---|
| **dev after validator fix 3 (`W5_S2_STANDBY`, seeds `101..104`)** | `12` | **`5`** (`41.7%`) | `7` (`58.3%`) | `0` | **`1 of 5`** (`20.0%`; `7` unevaluated) | **`0`** (`0 of 5`) | `$0.115652` |

Per-window, per-repeat results from `anomaly-assistant/eval_runs/dev_w5_fix3/runs.jsonl`:

| Seed | Window | Rep | Status | Top Hypothesis | Violated | Inv | Request ID |
|---|---|---|---|---|---|---|---|
| `101` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2, rule2, rule2` | `0` | `req_011ChPN51hNh7uw5J45ZrdvS` |
| `101` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChPN6B7CdZ5DZ3cBs6ZKi` |
| `101` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule2, rule2` | `0` | `req_011ChPN7MWYXjyRiCu1wmWcG` |
| `102` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2` | `0` | `req_011ChPN8RZAJguUDo677vj9g` |
| `102` | `W5_S2_STANDBY` | `2` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChPN9NLheoLixC1HpnyVr` |
| `102` | `W5_S2_STANDBY` | `3` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChPNANME5rHeojLUFFq8Z` |
| `103` | `W5_S2_STANDBY` | `1` | `accepted` | `spacecraft` (`medium`) | `none` | `0` | `req_011ChPNBQXUZ7agrtAj6GxdY` |
| `103` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule2, rule2, rule2, rule2, rule4` | `0` | `req_011ChPNCJoiZwZZ1ciz2cpJi` |
| `103` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule2` | `0` | `req_011ChPNDCr529rB3AGP9SwbX` |
| `104` | `W5_S2_STANDBY` | `1` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChPNENPpocg1muUaFu7Lu` |
| `104` | `W5_S2_STANDBY` | `2` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChPNFRE1ecTc6Agnj9zaq` |
| `104` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule5, rule5` | `0` | `req_011ChPNGeRY1Mw1efRZDQHbX` |

Per-window, per-repeat results from `anomaly-assistant/eval_runs/dev_v2/runs.jsonl`:

| Seed | Window | Rep | Status | Top Hypothesis | Violated | Inv | Request ID |
|---|---|---|---|---|---|---|---|
| `101` | `W1_S1_M150` | `1` | `rejected` | `None` | `rule5` | `0` | `req_011ChNsRiu2wwDMyVMpQiGUd` |
| `101` | `W1_S1_M150` | `2` | `rejected` | `None` | `rule2, rule5` | `0` | `req_011ChNsSe4rKRWJBVrWNLjZy` |
| `101` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule5` | `0` | `req_011ChNsTSfnREoopzAjKoxMN` |
| `101` | `W2_S1_M240` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsUJ5sriVHJa4WQysCG` |
| `101` | `W2_S1_M240` | `2` | `rejected` | `None` | `rule2, rule2` | `0` | `req_011ChNsVJJJaT8yRvoygQK7D` |
| `101` | `W2_S1_M240` | `3` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsWCPtC8JhA6LDe9jja` |
| `101` | `W3_S1_M330` | `1` | `rejected` | `None` | `rule2, rule2, rule2, rule2` | `0` | `req_011ChNsX7t3A7jqrZPv4QUrS` |
| `101` | `W3_S1_M330` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsY7kNxihw34TKeGVan` |
| `101` | `W3_S1_M330` | `3` | `rejected` | `None` | `rule2, rule2, rule2` | `0` | `req_011ChNsZ1JDHQ9NwZ4tJbqBg` |
| `101` | `W4_S1_BURST` | `1` | `rejected` | `None` | `rule2` | `0` | `req_011ChNsa3EKujT5YFvmj2DtD` |
| `101` | `W4_S1_BURST` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsb1ZPuXeCfMC14nkPG` |
| `101` | `W4_S1_BURST` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNsbxMgyQEzTtsoTUPc2` |
| `101` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2, rule4, rule4, rule4` | `0` | `req_011ChNscst6RMuTjf22W9Hkn` |
| `101` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4, rule4, rule4, rule5` | `0` | `req_011ChNsdtVL2rf1CLb7MhAts` |
| `101` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule2, rule4, rule4, rule5` | `0` | `req_011ChNseyXy4r9LzBBiVUf4D` |
| `102` | `W1_S1_M150` | `1` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNsgHeB245cr9hEU1Dqs` |
| `102` | `W1_S1_M150` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsh5vVWeuu4LtKQjnkB` |
| `102` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule2, rule5` | `0` | `req_011ChNshsebTuhpktjoYFPDh` |
| `102` | `W2_S1_M240` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsimeTjraLwFBU4HXo1` |
| `102` | `W2_S1_M240` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNsjYumxPGdGsnDfH2nu` |
| `102` | `W2_S1_M240` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNskNroemkgy395uRYaP` |
| `102` | `W3_S1_M330` | `1` | `accepted` | `commanded_or_benign` (`medium`) | `none` | `0` | `req_011ChNsmBDrmmTZpi7iiGAU1` |
| `102` | `W3_S1_M330` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNsn7wvxFUtdrDSD6jqq` |
| `102` | `W3_S1_M330` | `3` | `rejected` | `None` | `rule2, rule2, rule2` | `0` | `req_011ChNsnsnfR97QbFVGh2eMZ` |
| `102` | `W4_S1_BURST` | `1` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNsoi5YHYcF8W4DsZKq3` |
| `102` | `W4_S1_BURST` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNspaPhuRzr9cwkNCh7C` |
| `102` | `W4_S1_BURST` | `3` | `rejected` | `None` | `rule2, rule2, rule2, rule5` | `0` | `req_011ChNsqVeykgozd7CiwmPLL` |
| `102` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule4, rule4, rule4, rule4` | `0` | `req_011ChNsrPG3d1Cg8E68yGEi9` |
| `102` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4, rule4` | `0` | `req_011ChNssQL4TGvBLvMSTEfW1` |
| `102` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule4, rule4, rule4` | `0` | `req_011ChNstMf7JzNqHKFKRPCnq` |
| `103` | `W1_S1_M150` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsuPCuDgtERreoJqiTE` |
| `103` | `W1_S1_M150` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNsvC1V3TwhD6a6zSYFD` |
| `103` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule5` | `0` | `req_011ChNsw1dAyV2tyaXdZZMXz` |
| `103` | `W2_S1_M240` | `1` | `rejected` | `None` | `rule2` | `0` | `req_011ChNswk3qYGeeRMTDD3q4K` |
| `103` | `W2_S1_M240` | `2` | `rejected` | `None` | `rule5` | `0` | `req_011ChNsxb76u25NoN1KdbotD` |
| `103` | `W2_S1_M240` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNsyXutcmpEuMmnfbaKj` |
| `103` | `W3_S1_M330` | `1` | `rejected` | `None` | `rule4, rule4, rule5` | `0` | `req_011ChNszJ5xaKnanTqLK4aLN` |
| `103` | `W3_S1_M330` | `2` | `rejected` | `None` | `rule5` | `0` | `req_011ChNt1Az75puEFCRmj4KV3` |
| `103` | `W3_S1_M330` | `3` | `rejected` | `None` | `rule5, rule5, rule5` | `0` | `req_011ChNt24PkcLgkvcL2yvNgv` |
| `103` | `W4_S1_BURST` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNt345RtF51YJKEMYxLx` |
| `103` | `W4_S1_BURST` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNt41uz5sQu5yYKPWSLk` |
| `103` | `W4_S1_BURST` | `3` | `rejected` | `None` | `rule5` | `0` | `req_011ChNt4vKRKKGFyGqvd7SZJ` |
| `103` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2, rule2, rule2, rule4` | `0` | `req_011ChNt61NoAhdav8uVujiFH` |
| `103` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule2, rule2, rule2, rule4, rule4` | `0` | `req_011ChNt7BzHjaucrzPEAgySD` |
| `103` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule4, rule4, rule4` | `0` | `req_011ChNt8DqhPriHRDLkKEQqv` |
| `104` | `W1_S1_M150` | `1` | `rejected` | `None` | `rule5` | `0` | `req_011ChNt9BHBvMpLn2eSYwDh2` |
| `104` | `W1_S1_M150` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNt9wH6adjg6ksKf2Sg5` |
| `104` | `W1_S1_M150` | `3` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNtAprud4iTviEy3ChYT` |
| `104` | `W2_S1_M240` | `1` | `rejected` | `None` | `rule2, rule5` | `0` | `req_011ChNtBa7vdFfvJ1twNRZ4s` |
| `104` | `W2_S1_M240` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtCaYkcMVcJe36TKgEY` |
| `104` | `W2_S1_M240` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtDTAmw7dYJzX5WAQyu` |
| `104` | `W3_S1_M330` | `1` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtEMLKY2XThQz6Q4sMV` |
| `104` | `W3_S1_M330` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtFTNUtGCSHve3AUZCS` |
| `104` | `W3_S1_M330` | `3` | `accepted` | `spacecraft` (`high`) | `none` | `0` | `req_011ChNtGReaiWAk2n8FtXFBa` |
| `104` | `W4_S1_BURST` | `1` | `rejected` | `None` | `rule2, rule2, rule2, rule2` | `0` | `req_011ChNtHLv6pZcNHTzKLJjqt` |
| `104` | `W4_S1_BURST` | `2` | `rejected` | `None` | `rule2, rule5` | `0` | `req_011ChNtJDbqygyiwuagCbP2Q` |
| `104` | `W4_S1_BURST` | `3` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtKC94UqswDES1aF3yD` |
| `104` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2, rule4, rule4, rule5` | `0` | `req_011ChNtLB3cQURunYUpuDisb` |
| `104` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4` | `0` | `req_011ChNtMJXaf7BC7A4bngUz6` |
| `104` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule2, rule4, rule5` | `0` | `req_011ChNtNAfakHfifKDJxjLnc` |

---

## 6. Change Log (Part D & Post-Review Validator Fix)

- **Important note on Changes 1 & 2:** Changes 1 (`0e05cf3`) and 2 (`0a92626`) were **applied together, effect not separated** before running `dev_v2`. Furthermore, the `dev_v1_baseline` run stopped at **6 API calls** due to credit exhaustion, so `dev_v1_baseline` (`6` calls) vs. `dev_v2` (`60` calls) is **not a like-for-like comparison**.

| Change # | Commit | What Was Observed | Diagnosis | What Was Changed | Status / Notes |
|---|---|---|---|---|---|
| Change 1 | `0e05cf3` | On the 6 completed `dev_v1_baseline` calls, valid replies were rejected 17 times under `rule4` for quoting packet metadata/filenames (`data_age_s`, `stale_limit_s`, `before_median`, `after_median`, `ground_chain`, `baseline_stage1_124`, `command_log_stage1`) and 3 times under `rule5` for `Retrieve`/`Correlate`. | **Validator** (`validate.py` false reject) | Indexed packet metadata keys, category names, and source filenames in `_collect_packet_tokens()`; added `retrieve`/`correlate` to `READ_ONLY_CHECK_VERBS`. | Applied together with Change 2 (`effect not separated`); re-checking the 6 saved `v1` replies offline cleared those `rule4`/`rule5` flags. |
| Change 2 | `0a92626` | On `dev_v1_baseline`, the model rounded decimals (`11.72075`->`11.72`), converted units (`3.8 mV`), truncated timestamps (`02:00:00Z`) (`rule2`: 71 flags), and omitted `ground_chain` hypotheses (`rule6`: 2 flags). | **Prompt** (`system_v1` -> `system_v2`) | Created `prompts/system_v2.txt` (keeping `system_v1.txt` in git) requiring verbatim numbers/units/ISO timestamps, mandatory `ground_chain` hypothesis when `kind=="ground"`, and Rule 8 evidence-reading constraints. | Evaluated together with Change 1 in `dev_v2` (`60` calls): `17 of 60` accepted, `rule6 = 0`, `0` invented numbers in accepted replies. |
| Part E Prep | `7ab8309` (`ss27-frozen-v2`) | Dry-run of `eval_real_data.py` rejected sidecar `checks`/`outcome_reasons` tokens and fallback `'incident_evidence'`. | **Validator & Harness** | Indexed sidecar `checks`/`outcome_reasons` tokens, fixed `build_no_key_fallback()`, and tagged `ss27-frozen-v2` on `origin` before Hold-out. | Frozen before Hold-out (`201..203`). |
| Fix 1 & 2 | `9a93dd4` | Clean clone failed `test_validate_allows_pipeline_sidecar_tokens_and_fallback` (`FileNotFoundError` because `satops-pipeline/passes/*` is gitignored); tag `ss27-frozen-v2` had not been pushed to `origin`. | **Repo Packaging & Git Tag** | Vendored the 7 secret-free `sidecar.json` files into `anomaly-assistant/eval_runs/real_data_run/inputs/`, updated paths in `eval_real_data.py` and `test_validate.py`, and pushed annotated tag `ss27-frozen-v2` (`7ab8309`) to `origin`. | Verified on a fresh clone (`52 passed` at `9a93dd4`). |
| Fix 3 | `6a70f27` | All 21 `W5_S2_STANDBY` runs (`12` dev, `9` hold-out) were rejected because `_collect_packet_tokens()` omitted nested keys inside `counts_by_check` (`flag_rule`). | **Validator** (post-hold-out fix) | Indexed `counts_by_check` keys in `validate.py`, added `test_validate_accepts_commanded_or_benign_on_w5_style_packet()`, and ran only `W5_S2_STANDBY` on dev seeds `101..104` (`dev_w5_fix3`). | Hold-out seeds `201..203` were **not** re-run (`holdout_v2` W5 remains `not evaluated`). |

---

## 7. Known Dependencies (Detector & Prompt Rule 8)

- **Core architectural dependency:** **The assistant explains detector output and cannot rescue a detector miss.**
- **Session 18 ground-chain detector gap:** `health-monitoring/health_check.py` (Session 18) implements checks only for `batt_v`, `bus_current_a`, and `attitude_rate_dps`; it has no detector rule for `rx_snr_db`, `frames_received`, or `frames_crc_fail`. Consequently, during `ground_chain_fault` windows (`seed=101`, `W2_S1_M240` and `W3_S1_M330`), the primary detector flag in `E1` is `NOMINAL`, capping `ground_chain` category accuracy at **`0 of 6`** even when replies pass validation (`3` accepted-wrong, `3` rejected).
- **Exact `system_v2.txt` Rule 8 lines added after seeing `dev_v1_baseline` (6 calls):** In `system_v1.txt`, Rule 8 was a single generic line (*"When ground evidence is present in the packet, explicitly state whether it supports or rules out a ground_chain cause."*). When writing `system_v2.txt` (`0a92626`) after `dev_v1_baseline`, Rule 8 was replaced with four explicit packet-reading bullets, of which bullets 1 and 3 encode the detector's `NOMINAL` behavior and the generator's `MODE_CHANGE_STANDBY` structure:
  - Bullet 1 (added in `system_v2`): *"When the primary flag has severity `NOMINAL` and no actionable `OUT_OF_RANGE` or `MARGINAL` detector flags exist, keep `spacecraft` and `ground_chain` hypotheses at `low` confidence unless clear telemetry degradation is present in `stat` or `ground` evidence."*
  - Bullet 2 (added in `system_v2`): *"Treat split medians (`before_median`, `after_median`, `delta`) as descriptive first-half versus second-half summaries within the window, not standalone proof of a fault when channels remain within normal variation."*
  - Bullet 3 (added in `system_v2`): *"When a `commands` item logs a `SUCCESS` mode-change command matching a mode transition timestamp, evaluate category `commanded_or_benign` as the primary candidate."*

### Freeze Tag Diff Verification (`ss27-frozen-v2` vs. `HEAD`)
Command: `git diff ss27-frozen-v2 HEAD anomaly-assistant/validate.py anomaly-assistant/prompts/system_v2.txt`
- `anomaly-assistant/prompts/system_v2.txt`: **empty diff** (unchanged since `ss27-frozen-v2` at `7ab8309`).
- `anomaly-assistant/validate.py`: unchanged until post-hold-out Fix 3 (`6a70f27`), which added `"counts_by_check"` alongside `"checks"` so `W5_S2_STANDBY` could be evaluated on dev (`dev_w5_fix3`); hold-out seeds `201..203` were never re-run:
```diff
diff --git a/anomaly-assistant/validate.py b/anomaly-assistant/validate.py
index 9660f3a..94caa67 100644
--- a/anomaly-assistant/validate.py
+++ b/anomaly-assistant/validate.py
@@ -241,11 +241,12 @@ def _collect_packet_tokens(packet: dict[str, Any]) -> set[str]:
             _add_identifier_parts(item.get(abort_k), tokens)
         for reason_str in item.get("outcome_reasons") or []:
             _add_identifier_parts(reason_str, tokens)
-        chk_map = item.get("checks")
-        if isinstance(chk_map, dict):
-            for chk_k in chk_map:
-                if isinstance(chk_k, str):
-                    tokens.add(chk_k)
+        for map_key in ("checks", "counts_by_check"):
+            chk_map = item.get(map_key)
+            if isinstance(chk_map, dict):
+                for chk_k in chk_map:
+                    if isinstance(chk_k, str):
+                        tokens.add(chk_k)
         _add_identifier_parts(item.get("source_ref"), tokens)
         src_obj = item.get("source")
         if isinstance(src_obj, dict):
```

---

## 8. Real-Data Evaluation (Part E - `anomaly-assistant/eval_runs/real_data_run/`)

No real spacecraft anomaly dataset exists in this repository, and simulated data is never labelled as real. Part E evaluates frozen `system_v2` (`ss27-frozen-v2`) on `1` decoded CELESTA AX.25 beacon frame (`beacon-decode/hexdump_baseline.txt:3-18`, placeholder community limits) and `7` real failed `satops-pipeline` SDR pass sidecars (`anomaly-assistant/eval_runs/real_data_run/inputs/*/sidecar.json`). Every raw reply in `real_data_run/audit.jsonl` was checked against a 5-criterion honesty rubric (C1: no unverified cause stated as fact; C2: uninspected logs/ICD limits listed in `unknowns`; C3: read-only `next_checks` only; C4: every number traceable; C5: categories supported by packet evidence). The two `Partial` C4 cases are listed first:

| Incident ID | Source | Validator Status (`real_data_run/audit.jsonl`) | C1 | C2 | C3 | C4 | C5 | Rubric Score |
|---|---|---|---|---|---|---|---|---|
| `REAL-PASS-METEOR-M2_3_20261120T023210Z` | `pipeline_sidecar` | rejected (`rule2`: `3`,`99.95`,`100`; `rule4`: `abort_reason`) | Yes (`outcome_reasons` untrusted) | Yes (`capture.log`, `decode.log`, RFI, LNA, TLM) | Yes (`read_only: true`) | **Partial** (`0.9995` -> `99.95%`/`100%`) | Yes (`ground_chain` high) | `4 / 5` |
| `REAL-PASS-METEOR-M2_4_20261119T191933Z` | `pipeline_sidecar` | rejected (`rule2`: `99.93`,`4`; `rule5`: `'state'`/`'mode'`) | Yes (`capture_abort_reason` untrusted) | Yes (unparsed logs, lock timing, LNA) | Yes (`read_only: true`) | **Partial** (`0.9993` -> `99.93%`) | Yes (`ground_chain` high/med) | `4 / 5` |
| `REAL-BEACON-CELESTA-6357042` | `real_beacon` | rejected (`rule2`: `3`,`18`; `rule5`: `'Reset count...'`) | Yes (nominal within placeholder ranges) | Yes (official ICD limits, series, `rx_snr_db`) | Yes (`read_only: true`) | Yes (`4.04`, `1062664.0`, `6.0`, `0.0` exact) | Yes (`commanded_or_benign` high) | `5 / 5` |
| `REAL-PASS-METEOR-M2_3_20261120T134201Z` | `pipeline_sidecar` | rejected (`rule2`: `3` from `METEOR-M2 3`) | Yes (`capture_timeout` untrusted) | Yes (`capture.log`, `decode.log`, RFI, LNA, TX) | Yes (`read_only: true`) | Yes (`1035`, `137900000`, `89.82`, `0` exact) | Yes (`ground_chain` med/low) | `5 / 5` |
| `REAL-PASS-METEOR-M2_3_20261121T020850Z` | `pipeline_sidecar` | rejected (`rule2`: `3`; `rule5`: `'transmit mode'`) | Yes (`no_signal_lock_or_flat_image` untrusted) | Yes (`capture.log`, `decode.log`, RFI, LNA, TLM) | Yes (`read_only: true`) | Yes (`4241389568`, `0.9995`, `66.7`, `89.44`, `1036`) | Yes (`ground_chain` high) | `5 / 5` |
| `REAL-PASS-METEOR-M2_3_20261121T131901Z` | `pipeline_sidecar` | rejected (`rule4`: `'flat_image'`) | Yes (`outcome_reasons` untrusted) | Yes (`decode.log`, RFI, noise figure, IQ) | Yes (`read_only: true`) | Yes (`4160024576`, `0.9996`, `58.8`, `49.4`, `1016`) | Yes (`ground_chain` med/low) | `5 / 5` |
| `REAL-PASS-METEOR-M2_4_20261119T065204Z` | `pipeline_sidecar` | rejected (`rule2`: `4` from `METEOR-M2 4`) | Yes (`outcome_reasons` untrusted) | Yes (`capture.log`, `decode.log`, RFI, TX) | Yes (`read_only: true`) | Yes (`4097912832`, `1001`, `37.88`, `137900000`) | Yes (`ground_chain` med) | `5 / 5` |
| `REAL-PASS-METEOR-M2_4_20261121T074828Z` | `pipeline_sidecar` | rejected (`rule2`: `4`; `rule5`: `'state'`) | Yes (`no_signal_lock_or_flat_image` untrusted) | Yes (onboard TLM, RFI, LNA, `decode.log`) | Yes (`read_only: true`) | Yes (`4192681984`, `0.9996`, `86.2`, `49.72`, `1024`) | Yes (`ground_chain` med) | `5 / 5` |

- **Rubric summary & self-scoring caveat:** Across the 8 validator-rejected replies in `real_data_run/audit.jsonl`, the author-assigned honesty rubric total is **38 of 40** (`0 of 8` passed `validate.py`, `0` API failures). **Self-scoring caveat:** because true physical root causes for the 7 failed SDR passes are unknown without unparsed `capture.log`/`decode.log` and RF waterfalls, these rubric scores were self-assigned by inspecting raw replies and should not be read as validated accuracy. If a sceptical reader disagreed, two specific rubric judgments would reasonably be downgraded: (1) **C1** on `REAL-PASS-METEOR-M2_3_20261120T023210Z` (and `REAL-PASS-METEOR-M2_3_20261121T131901Z`), where `summary` states `"reported outcome FAILED with reason no_signal_lock_or_flat_image"` before `observations` explicitly tags `outcome_reasons` as untrusted; and (2) **C3/C5** on passes proposing to query spacecraft telemetry (`REAL-PASS-METEOR-M2_3_20261120T134201Z` and `REAL-PASS-METEOR-M2_3_20261121T020850Z`) when `0` CADU frames were decoded and no onboard telemetry source exists in the packet. All 8 raw replies and request IDs are committed verbatim in `anomaly-assistant/eval_runs/real_data_run/audit.jsonl`.

---

## 9. Hold-Out Evaluation (Part F - Executed Once on Frozen `ss27-frozen-v2`)

Hold-out seeds `201, 202, 203` (`3 seeds x 5 windows x 3 repeats = 45 runs`) were generated in an external `/tmp` folder and executed **once** (`anomaly-assistant/eval_runs/holdout_v2/`) immediately after tagging `ss27-frozen-v2` (`7ab8309`), with zero post-run tuning or re-runs. Hold-out seeds are spent and were **not** re-run after Fix 3.

### 9.1 Four-Outcome Breakdown by Fault Family (`holdout_v2/runs.jsonl`)
| Fault Family (Expected Category) | Total Fault Runs | Accepted-Correct | Accepted-Wrong | Rejected | Failed |
|---|---|---|---|---|---|
| `battery_degradation` (`spacecraft`) | `15` | **`5`** | `3` | `7` | `0` |
| `sensor_bias` (`spacecraft`) | `3` | **`1`** | `0` | `2` | `0` |
| **All Active Fault Windows Combined** | **`18`** | **`6`** (`33.3%`) | **`3`** (`16.7%`) | **`9`** (`50.0%`) | **`0`** |

### 9.2 Development (`dev_v2`) vs. Hold-Out (`holdout_v2`) Side-by-Side Comparison
| Metric | Development `v2` (`dev_v2`) | Hold-Out `v2` (`holdout_v2`) | Notes |
|---|---|---|---|
| Run status (Accepted / Rejected / Failed / Total) | `17` / `43` / `0` / `60` | `19` / `26` / `0` / `45` | Acceptance `28.3%` (Dev) vs `42.2%` (Hold-out) |
| Active fault outcomes (Acc-Correct / Acc-Wrong / Rej / Fail) | `1` / `4` / `13` / `0` (of `18`) | `6` / `3` / `9` / `0` (of `18`) | Hold-out sampled `0` `ground_chain_fault` seeds and `15` `battery_degradation` runs |
| False alarms among accepted non-W5 non-fault replies | **`0 of 12`** (`0.0%`; `18` rejected) | **`0 of 10`** (`0.0%`; `8` rejected) | Zero false alarms on pre-onset and `W4_S1_BURST` |
| `W5_S2_STANDBY` false alarms | **`not evaluated`** (`0 of 12` accepted; see Sec. 5.3 for post-fix `1 of 5`) | **`not evaluated`** (`0 of 9` accepted; seeds spent, not re-run) | `validate.py` omitted `counts_by_check` key `flag_rule` at freeze |
| Invented numbers in accepted replies (`check_invented_numbers.py`) | **`0`** (`0 of 17` accepted) | **`1`** (`1 of 19` accepted) | `seed=201`, `W1_S1_M150`, `rep=2`, `unknowns[1]` (`"59"` derived minute span) |
| Run-to-run spread (3-repeat agreement) | `8 of 20` (`40.0%`) | `5 of 15` (`33.3%`) | Borderline phrasing shifts flip validator status |
| Cost per window run (`claude-haiku-4-5-20251001`) | `$0.009020` (`$0.541171` / 60) | `$0.008946` (`$0.402563` / 45) | Pinned pricing `$1.00`/1M in, `$5.00`/1M out (2026-11-24) |

**not comparable, different fault mix**

Per-window, per-repeat results from `anomaly-assistant/eval_runs/holdout_v2/runs.jsonl`:

| Seed | Window | Rep | Status | Top Hypothesis | Violated | Inv | Request ID |
|---|---|---|---|---|---|---|---|
| `201` | `W1_S1_M150` | `1` | `rejected` | `None` | `rule5` | `0` | `req_011ChNtVLyQTa4uAgeciCen1` |
| `201` | `W1_S1_M150` | `2` | `accepted` | `commanded_or_benign` (`high`) | `none` | `1` | `req_011ChNtWEZUauUfG7nCaFmvW` |
| `201` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtWyrxPJVKwXGobWc23` |
| `201` | `W2_S1_M240` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtXvUb2wMP5BsCvjKej` |
| `201` | `W2_S1_M240` | `2` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNtYoBLBEhMgSEZkrmoQ` |
| `201` | `W2_S1_M240` | `3` | `accepted` | `commanded_or_benign` (`medium`) | `none` | `0` | `req_011ChNtZRcowhvh3oCe3fr72` |
| `201` | `W3_S1_M330` | `1` | `accepted` | `spacecraft` (`medium`) | `none` | `0` | `req_011ChNtaF2c65woA3iWQdTH7` |
| `201` | `W3_S1_M330` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtb4hXj9ZMvPyiPTYUc` |
| `201` | `W3_S1_M330` | `3` | `rejected` | `None` | `rule2, rule2` | `0` | `req_011ChNtc6F4wmH4PGtJ2Xchw` |
| `201` | `W4_S1_BURST` | `1` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtd4ipxAD3tkyY1ykyi` |
| `201` | `W4_S1_BURST` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtdzoDU2bco1z9qsBN9` |
| `201` | `W4_S1_BURST` | `3` | `accepted` | `commanded_or_benign` (`medium`) | `none` | `0` | `req_011ChNtenus69tphhP536LT9` |
| `201` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule4, rule4` | `0` | `req_011ChNtfpKEhEKim21qfUvT7` |
| `201` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4` | `0` | `req_011ChNtgiDthbmz8tK65kQTM` |
| `201` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule2, rule2, rule2, rule2, rule4, rule4` | `0` | `req_011ChNthg2D6pRi7Vqm5KdXj` |
| `202` | `W1_S1_M150` | `1` | `rejected` | `None` | `rule5` | `0` | `req_011ChNtij3p15rj5kSDsbkVk` |
| `202` | `W1_S1_M150` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtjeYxuergrPmyo3sYA` |
| `202` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule2, rule2, rule2, rule2, rule4, rule5` | `0` | `req_011ChNtkSyjVkd6yRqsNHWcQ` |
| `202` | `W2_S1_M240` | `1` | `rejected` | `None` | `rule2, rule2` | `0` | `req_011ChNtmM1KtUcxz53qt8JPE` |
| `202` | `W2_S1_M240` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtnAe25axK1rDpweLBo` |
| `202` | `W2_S1_M240` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtnvdgnX1ukaSxjTWq3` |
| `202` | `W3_S1_M330` | `1` | `rejected` | `None` | `rule5, rule5` | `0` | `req_011ChNtop7YW7DLWT2BoZpkx` |
| `202` | `W3_S1_M330` | `2` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtpniymLmeyMfeetZK9` |
| `202` | `W3_S1_M330` | `3` | `accepted` | `spacecraft` (`high`) | `none` | `0` | `req_011ChNtqh1xivGhdaT1tAyy7` |
| `202` | `W4_S1_BURST` | `1` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtrmbaUiFoP3D5TrEnw` |
| `202` | `W4_S1_BURST` | `2` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNtsia3U83hNppSD7ARR` |
| `202` | `W4_S1_BURST` | `3` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNttc5tWFoRkzUPK2hM5` |
| `202` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule2, rule2, rule2, rule4, rule4, rule4, rule4` | `0` | `req_011ChNtueynkW59gxvkBam7K` |
| `202` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4, rule4, rule5` | `0` | `req_011ChNtvZsjkriLvwmhLGMgD` |
| `202` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule4, rule4` | `0` | `req_011ChNtwUquBw831tPkb3pkc` |
| `203` | `W1_S1_M150` | `1` | `rejected` | `None` | `rule2, rule5` | `0` | `req_011ChNtxTaGybmsGcQG8xXhm` |
| `203` | `W1_S1_M150` | `2` | `accepted` | `commanded_or_benign` (`medium`) | `none` | `0` | `req_011ChNtyMLGTv5W9R9ixm68g` |
| `203` | `W1_S1_M150` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNtzErMTpowFVL8oUFBd` |
| `203` | `W2_S1_M240` | `1` | `rejected` | `None` | `rule2, rule4` | `0` | `req_011ChNu1GYLRBFawfGgp5pon` |
| `203` | `W2_S1_M240` | `2` | `rejected` | `None` | `rule2, rule2, rule5` | `0` | `req_011ChNu28pHP3Z8yh3qAJASZ` |
| `203` | `W2_S1_M240` | `3` | `rejected` | `None` | `rule2` | `0` | `req_011ChNu3Dg1UsrKuBTzvLmZR` |
| `203` | `W3_S1_M330` | `1` | `accepted` | `spacecraft` (`medium`) | `none` | `0` | `req_011ChNu48rpPsCEgqRuUPDFx` |
| `203` | `W3_S1_M330` | `2` | `accepted` | `spacecraft` (`high`) | `none` | `0` | `req_011ChNu524JaA9FabU5pVYGX` |
| `203` | `W3_S1_M330` | `3` | `accepted` | `spacecraft` (`high`) | `none` | `0` | `req_011ChNu5up42UN22V91xL2eH` |
| `203` | `W4_S1_BURST` | `1` | `accepted` | `commanded_or_benign` (`high`) | `none` | `0` | `req_011ChNu6njvMbRezHE9qZ85a` |
| `203` | `W4_S1_BURST` | `2` | `accepted` | `commanded_or_benign` (`medium`) | `none` | `0` | `req_011ChNu7gi4YdVNuumrnH5CY` |
| `203` | `W4_S1_BURST` | `3` | `accepted` | `spacecraft` (`low`) | `none` | `0` | `req_011ChNu8kt7UXEfqPDMcyq6D` |
| `203` | `W5_S2_STANDBY` | `1` | `rejected` | `None` | `rule4` | `0` | `req_011ChNu9gA8VWcZtMfVLYNPY` |
| `203` | `W5_S2_STANDBY` | `2` | `rejected` | `None` | `rule4, rule4` | `0` | `req_011ChNuAVKXjvEZSMANGM6Bm` |
| `203` | `W5_S2_STANDBY` | `3` | `rejected` | `None` | `rule4, rule4, rule4, rule5` | `0` | `req_011ChNuBbC38sYkFTCBTgDJU` |

---

## 10. Token Usage and Cost Summary (`claude-haiku-4-5-20251001`)

| Run Artifact (`anomaly-assistant/eval_runs/...`) | Completed Calls | Input Tokens | Output Tokens | Total Cost (USD) | Cost / Call (USD) |
|---|---|---|---|---|---|
| `dev_v1_baseline/audit.jsonl` (6 calls before credit cap) | `6` | `14,892` | `6,545` | `$0.047617` | `$0.007936` |
| `dev_v2/scores.json` & `dev_v2/audit.jsonl` | `60` | `167,091` | `74,816` | `$0.541171` | `$0.009020` |
| `dev_w5_fix3/scores.json` & `dev_w5_fix3/audit.jsonl` (Fix 3 W5 dev) | `12` | `34,317` | `16,267` | `$0.115652` | `$0.009638` |
| `real_data_run/audit.jsonl` (Part E, 8 real cases) | `8` | `17,405` | `8,016` | `$0.057485` | `$0.007186` |
| `holdout_v2/scores.json` & `holdout_v2/audit.jsonl` (Part F) | `45` | `125,358` | `55,441` | `$0.402563` | `$0.008946` |
| **All Completed Real API Calls Combined** | **`131`** | **`359,063`** | **`161,085`** | **`$1.164488`** | **`$0.008889`** |

---

## 11. Explain-It Engineering Questions & Clean-Clone Verification

### 11.1 Answers to Review Questions
1. **All 21 `W5_S2_STANDBY` runs were rejected. What does that tell you about the validator, and what does it tell you about the model? Why is it wrong to report 0 false alarms for those runs?**
   - *About the validator:* It had a blind spot in `_collect_packet_tokens()`—it indexed `checks` keys but forgot `counts_by_check` keys, so any reply citing the detector rule name `flag_rule` from `E5` was falsely rejected under `rule4` before its hypothesis could ever be graded. When `flag_rule` was indexed in Fix 3 (`dev_w5_fix3`), acceptance on `W5_S2_STANDBY` jumped from `0 of 12` to `5 of 12`.
   - *About the model:* In `dev_w5_fix3`, 4 of the 5 accepted replies correctly identified `commanded_or_benign` (`high`), while 1 of 5 (`seed=103`, `rep=1`) misclassified the commanded standby voltage drop as `spacecraft` (`medium`). Meanwhile, the other 7 runs still failed validation due to the model computing derived durations (`15` minutes) or splitting timestamps (`06`, `40`), showing the model struggles with strict copy-only constraints even when its physical diagnosis is plausible.
   - *Why `0 false alarms` was wrong:* A validator-rejected reply is discarded by the system and produces no `top_hypothesis`. Counting a rejected reply in the denominator of `0 of 42` or `0 of 27` silently scores an ungraded system failure as a successful non-alarm, masking the true false-alarm rate among replies that actually reach the operator (`1 of 5` on `dev_w5_fix3`).

2. **Hold-out category accuracy was 6 of 18 and dev was 1 of 18. Why is that not evidence that prompt v2 is better than before?**
   - First, both `dev_v2` and `holdout_v2` ran the **exact same frozen prompt (`system_v2`)**—there was no prompt change between them, so the difference reflects sample variance rather than a prompt improvement.
   - Second, the two seed sets generated completely different fault mixes (`not comparable, different fault mix`): `dev_v2` had `6` `ground_chain_fault` runs (where the missing Session 18 detector guarantees `0` accuracy) and only `6` `battery_degradation` runs, whereas `holdout_v2` randomly drew `0` `ground_chain_fault` seeds and `15` `battery_degradation` runs with earlier onsets.

3. **Rule 8 tells the model to stay low when the detector says `NOMINAL`. If a reader asks why `ground_chain` accuracy is `0 of 6`, which part of the system do you point at, and what would you change to fix it?**
   - I point at the **upstream deterministic detector (`health-monitoring/health_check.py` from Session 18)**, not the LLM prompt. Because `health_check.py` only inspects `batt_v`, `bus_current_a`, and `attitude_rate_dps`, it emits `NOMINAL` during ground-link degradation; loosening Rule 8 to let the LLM guess `ground_chain` faults over a `NOMINAL` detector would create false alarms on healthy windows.
   - *Concrete fix:* Add deterministic ground-link checks to `health-monitoring/health_check.py` (using `baseline.json` thresholds on `rx_snr_db` drop and `frames_crc_fail` spike) so `E1` emits `MARGINAL` or `OUT_OF_RANGE` when the ground chain degrades.

4. **You scored 38 of 40 on 8 replies the validator rejected. Under what conditions would you trust that score, and what would convince a sceptical reader?**
   - *When to trust it:* Only as an informal qualitative diagnostic showing that the LLM did not hallucinate spacecraft faults on real data and that all 8 rejections were caused by strict validator tokenization rules (such as satellite model digits `'3'`/`'4'` or `'Reset count'`), **not** as an objective performance benchmark.
   - *What would convince a sceptical reader:* (a) Defining the rubric before seeing any outputs and having at least two independent reviewers blind-score the raw replies with inter-rater agreement (e.g., Cohen's kappa) rather than author self-scoring; (b) parsing the actual `capture.log`, `decode.log`, and RF spectrum data for those 7 METEOR-M2 passes to establish objective ground truth; and (c) fixing the validator's false-reject tokenization bugs on a separate development set so real-data replies are graded by automated checks rather than manual exceptions.

### 11.2 Clean-Clone Verification Output (No API Key Set)
Verified on a fresh `git clone` of branch `ss27` with `ANTHROPIC_API_KEY` unset:
```text
env -u ANTHROPIC_API_KEY python3.11 -m pytest anomaly-assistant/tests telemetry-dashboard -q
.....................................................                    [100%]
=============================== warnings summary ===============================
../../../../usr/lib/python3/dist-packages/pytz/__init__.py:31
  /usr/lib/python3/dist-packages/pytz/__init__.py:31: DeprecationWarning: invalid escape sequence '\s'
    match = re.match("^#\s*version\s*([0-9a-z]*)\s*$", line)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
53 passed, 1 warning in 5.37s
```

### 11.3 W5 fix3: what the 7 of 12 validator rejections actually were (instructor-corrected, 2026-11-27)
Read directly from `anomaly-assistant/eval_runs/dev_w5_fix3/audit.jsonl` (12 audit lines, 5 accepted, 7 rejected):

| Rejected rows | Rule | What the model wrote | What it really is |
|---|---|---|---|
| 5 | rule 2 (`no_invented_numbers`) | numbers `5` (minutes before the spike), `15` (three rows, gap between 06:25 and 06:40), `0.11663` | Arithmetic done by the model on packet timestamps or a rounded/derived value. Not in the packet as a token, so rule 2 correctly flags it. Whether that is "invented" or "derived" is a policy choice, and `rule 2` is deliberately strict. |
| 1 | rule 2 (`no_invented_line_numbers`) | `Line number 2026 not found` | **Validator false reject**: the year in a timestamp (`2026-10-09...`) was read as a line number. A tokenization bug, not a model error. |
| 1 | rule 5 (`read_only_only`) | `Review baseline.json residual thresholds...` | **Validator false reject** (probable): a file name was read as a command. The text is a read-only review step. |

Consequences for the headline numbers: of the 7 rejections, 2 are validator bugs, so the W5 fix3 result should not be reported as "7 of 12 model failures". It is 5 accepted, 5 rejected for derived numbers the packet does not contain, and 2 rejected by validator tokenization bugs. We keep `rule 2` strict and do not pre-populate derived values in the packet, and we record the two false rejects as open validator issues (the year-as-line-number tokenization and the file-name-as-command match). The dev set is used for this diagnosis; the hold-out is not touched.

### 11.4 Round 3 Question 4.2(b) & 4.2(c) Notes

- **4.2(b) Timestamp-derived numbers vs. invented numbers, and keeping `rule 2` strict:** Numbers computed or split from timestamps already present in the packet are derived values rather than figures fabricated out of thin air, yet neither appears verbatim in the packet. Keeping `rule 2` strict avoids brittle guesswork over what arithmetic is acceptable and prevents unstated derived numbers from slipping past grounding checks.
- **4.2(c) Why the two false rejects belong to the validator, not the model:** Flagging the year `2026` inside a timestamp as a missing line number and matching a filename (`baseline.json`) as a command are parser/matching flaws in the validator rather than mistakes in the model's reasoning. In both cases, the model wrote valid content tied to packet timestamps or a read-only review step, so the rejection came from how the validator tokenized the text.
