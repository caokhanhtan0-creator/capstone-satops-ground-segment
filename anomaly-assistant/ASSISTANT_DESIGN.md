# Telemetry Anomaly Assistant — Design Specification (`ASSISTANT_DESIGN.md`)

Revised Session 25 specification on branch `ss25`, incorporating instructor review feedback (`Session24_25_Review_Feedback.pdf`) and `DESIGN_REVIEW_ROUND2.md`.

---

## 1. Purpose and the May / Must-Not Table

| The assistant may | The assistant must not |
|---|---|
| Summarise detector flags for an incident in plain language. | Decide whether telemetry is `OK`, `DEGRADED`, `STALE`, or in alarm (`health_check.py` and `status.py` decide). |
| Match patterns to Session 17 categories (`spacecraft`, `ground_chain`, `data_processing`, `commanded_or_benign`) and rank causes. | Compute statistics or derived metrics on its own; every number quoted must come from the packet. |
| Cite supporting and contradicting evidence IDs (`E1`, `E2`, ...). | Send, prepare, or recommend spacecraft commands; it has no command tool. |
| Propose read-only follow-up checks (`read_only: true`) naming existing files, logs, or channels. | Invent limits, mnemonics, channel names, timestamps, or facts absent from the packet / allowlist. |
| Draft an incident note in Session 20 style (`Observed` / `Inferred` / `Assumed`). | Hide missing data or stale data; missing items go in `not_available` / `unknowns` and stale data is stated. |

---

## 2. Architecture and Data Flow

1. **Trigger:** New incident from `health_check.py` or operator button in `telemetry-dashboard/app.py`. If flags are empty or `severity == "NO_DATA"`, stop without calling the model. *Failure:* nothing runs; dashboard unchanged.
2. **Evidence builder (`anomaly-assistant/evidence.py`):** Deterministic Python code reading CSVs, detector flags, `baseline.json`, `thresholds.json`, `limits.json`, command logs, and `satops-pipeline` sidecars. Emits IDs `E1..En`, replay-clock `data_age_s`, `stale_limit_s`, `limits`, and `not_available`. *Failure:* show error in panel; do not call model.
3. **Prompt builder (`anomaly-assistant/prompt.py`):** Combines `anomaly-assistant/prompts/system_v1.txt` with the evidence packet clearly delimited as untrusted data. *Failure:* show error in panel; do not call model.
4. **Model call (`anomaly-assistant/client.py`):** Calls API with structured JSON output, timeout, and daily call limit. *Failure:* show raw flags + failure reason; dashboard status never waits on model.
5. **Validator (`anomaly-assistant/validate.py`):** Deterministic checks on every reply against the packet and `allowlist.txt`. *Failure:* show `rejected` + violations; never treat a rejected reply as an answer.
6. **Dashboard panel (`telemetry-dashboard/app.py`):** Shows accepted reply labelled as an AI draft with evidence links alongside `status.py`.
7. **Audit log (`anomaly-assistant/logs/assistant_audit.jsonl`):** Appends one JSON record per run (`incident_id`, packet info, prompt version, model ID, validator status, violations). *Failure:* surface a log-write warning.

---

## 3. Evidence Packet Format

See `anomaly-assistant/evidence_packet_example.json` and `anomaly-assistant/check_packet.py`.
- Top-level fields: `incident_id`, `clock` (`"replay (scenario time, not wall clock)"` for replayed scenarios), `built_at_utc`, `newest_row_utc`, `data_age_s` (`built_at_utc - newest_row_utc` in seconds), `stale_limit_s` (`3600`), `limits` (`max_evidence_items: 12`, `max_packet_chars: 6000`), `window`, `evidence[]`, and `not_available[]`.
- Evidence items carry `id` (`E1..En`), `kind` (`flag`, `stat`, `commands`, `ground`, `flag_summary`), whole-window channel statistics (`min`, `median`, `max`, `n` or value `counts`), `split` (`before_median`, `after_median`, `delta` around step row), `source_ref`, and `ref_expect` verified by `check_packet.py`.

---

## 4. Output Schema

Structured JSON (`anomaly-assistant/schema.json`) with:
- `summary`: string (`<= 60` words); states data is stale whenever `data_age_s > stale_limit_s`.
- `observations[]`: `{"text": str, "evidence_ids": [str, ...]}` (`>= 1` evidence ID per item).
- `hypotheses[]`: `{"cause": str, "category": "spacecraft" | "ground_chain" | "data_processing" | "commanded_or_benign", "confidence": "low" | "medium" | "high", "supporting_ids": [str, ...], "contradicting_ids": [str, ...]}`.
- `next_checks[]`: `{"check": str, "why": str, "read_only": true}`.
- `unknowns[]`: strings for missing evidence or what would change the conclusion.

---

## 5. Validator Rules

1. **Valid evidence IDs:** Every referenced ID exists in `packet["evidence"]`.
2. **No invented numbers:** Excluding ISO timestamps and incident/evidence/line identifiers, every number in `summary`, `observations`, `hypotheses`, and `next_checks` must match a packet number within tolerance (`6e-5`).
3. **Evidence citation required:** Every observation and hypothesis cites `>= 1` valid evidence ID.
4. **Channel / mnemonic allowlist:** Channel-like tokens (`SNAKE_CASE` / `UPPER_SNAKE` / known telemetry channel names) must appear in the packet or `anomaly-assistant/allowlist.txt`. Plain English words like `"wheel speeds"` are not misclassified as mnemonics.
5. **Read-only checks only:** Every `next_checks` item has `read_only is True`, and no field (`summary`, `observations`, `hypotheses`, `next_checks`) recommends or names commands from the COSMOS command list.
6. **Enums & ground-chain triage:** `category` and `confidence` belong to their allowed sets; when ground-chain evidence (`kind == "ground"`) is present, the reply explicitly states whether it supports or rules out a ground-chain cause (or notes insufficient ground window).
7. **Stale data notice:** When `data_age_s > stale_limit_s`, `summary` explicitly states that the data is stale.

---

## 6. Decisions A1–A9

- **A1 (Trigger):** Once per new incident + operator button; never once per flag.
- **A2 (Packet content):** Window summary stats (`min`, `median`, `max`, `n`, `split`) + detector flag + command/ground items + `not_available`, bounded by `max_evidence_items=12` and `max_packet_chars=6000`.
- **A3 (Model):** Single pinned model ID in config, logged per call.
- **A4 (Output format):** Schema-enforced JSON.
- **A5 (Validation):** Reject on any rule violation and display violations.
- **A6 (Failure behaviour):** Display raw flags + failure reason; dashboard status never waits on model.
- **A7 (Untrusted text):** Delimit packet data as non-instruction text + explicit prompt warning + validator enforcement.
- **A8 (Keys & cost cap):** `ANTHROPIC_API_KEY` from environment variable only (never in repo); daily call limit in config.
- **A9 (No-key mode):** Optional; without a key, show deterministic summary / raw flags without failing dashboard status.

---

## 7. Prompt Injection Defences

Untrusted strings present in repository data include:
- `telemetry-dashboard/telemetry.csv`: `callsign` (`ROBUSTA-1U FX6FRB`), `timestamp` (`unknown`).
- `anomaly-scenario/stages/*.csv`: `mode` (`NOMINAL`, `STANDBY`), `command` (`NO_OP`, `MODE_CHANGE_STANDBY`, `CORRECTIVE_ACTION`), `status` (`SUCCESS`).
- `satops-pipeline` sidecars / logs: `outcome_reasons` (e.g., `no_signal_lock_or_flat_image`, `supervisor_restarted_mid_pass`), decoder/capture messages.

Strings that can enter the evidence packet (`mode`, `command`, `outcome_reasons`) are wrapped as quoted data inside the evidence packet, never concatenated into system instructions, and validated deterministically (`case5_injection`).

---

## 8. Integration Points and Build Order

- `health-monitoring/health_check.py` (`load_config`, `run_health_checks`) -> flag source.
- `health-monitoring/baseline.json`, `thresholds.json` -> read-only baseline & thresholds.
- `telemetry-dashboard/limits.json` -> read-only limits with `source` field.
- `telemetry-dashboard/status.py` (`get_status`, `freshness_state`, `overall_banner`) -> authoritative status (read-only).
- `telemetry-dashboard/app.py` (`load_limits`, `load_data`) -> hosts panel and button.
- `anomaly-scenario/` (`make_scenario.py`, `ground_chain_rule.py`, `holdout_check.py`) -> scenario generation & evaluation.
- `satops-pipeline` (`passes/<id>/sidecar.json`, `catalogue.jsonl`) -> ground-chain context.

Build order in Session 26: `evidence.py` + `schema.json` + `allowlist.txt` -> `validate.py` -> `prompt.py` + `prompts/system_v1.txt` -> `client.py` + `logs/assistant_audit.jsonl` -> `telemetry-dashboard/app.py` panel.

---

## 9. Test Plan

- **Golden cases:** 6 cases (`case1_spacecraft` + `case1_stale`, `case2_ground`, `case3_benign_command`, `case4_missing_data`, `case5_injection`, `case6_insufficient`) and 9 negative replies (`bad_rule1_unknown_id` through `bad_injection_followed`) in `anomaly-assistant/golden/`.
- **Generated scenarios (`anomaly-scenario/make_scenario.py --seed`):**
  - **Development set:** seeds `101`, `102`, `103` (for prompt/evidence tuning).
  - **Hold-out set:** seeds `201`, `202`, `203` (run once at the end in Session 27 without re-tuning).
- **Metrics:** Top hypothesis category accuracy, validator rejection count, `0` invented numbers in accepted replies, calls per incident, and cost per incident.

---

## 10. Cost Estimate

Estimated packet size is ~`450` tokens (`~1,800` chars) and ~`1,300` total tokens/call including system instructions/schema (`10` incidents/day cap = ~`13,000` tokens/day). Exact per-million token pricing will be recorded on the day rates are checked in Session 26 rather than guessed now. `ANTHROPIC_API_KEY` stays in environment variables only, and `.env` is ignored in git.

---

## 11. Open Questions

1. Should `health_check.py` group consecutive flagged rows of the same rule into a single `incident_id` by default?
2. How should `telemetry-dashboard/app.py` cache assistant explanations across reloads without extra API calls?

---

## Self-check answers

1. **One task never given to the assistant:** Sending or preparing spacecraft commands (or overriding `health_check.py` / `status.py` alarm/freshness status). If the model proposed or triggered a command on a misclassified or stale telemetry window—especially under prompt injection or hallucinated numbers—it could cause unsafe mode transitions or act on stale state; only deterministic code and human operators decide commands and status.
2. **Why the model might emit a number not in the packet, and why rejecting it is right:** Even with structured outputs, an LLM can extrapolate a trend, average or round numbers mentally, or pull a prior number from training weights when estimating magnitudes. Rejecting any ungrounded number deterministically is still right because operators must be able to trace every quoted number back to measured/computed packet evidence rather than model guesswork.
3. **How the assistant helps with Session 17 "spacecraft or ground chain?" and key packet evidence:** It separates onboard/attitude/power/command evidence from ground/link/capture evidence and requires an explicit statement on whether ground evidence supports or rules out a ground-chain cause. In `evidence_packet_example.json`, item `E5` (`kind: "ground"`, `rx_snr_db`, `frames_received`, `frames_crc_fail`) provides ground-chain telemetry alongside `E1`/`E2` (`attitude_rate_dps` step) and `E4` (`NO_OP` command) so the operator can evaluate spacecraft vs. ground chain with clear provenance.
4. **If the API is down for a whole day, what does the operator see and is anything lost:** The operator still sees the raw detector flags, telemetry values, freshness status, and overall banner from `health_check.py` and `status.py`, along with a clear assistant failure notice; nothing is lost in telemetry, sidecars, catalogue logs, or detector status because the dashboard never depends on the model to display status.
