# Design Review — Telemetry Anomaly Assistant (`DESIGN_REVIEW.md`)

Critical review of draft `anomaly-assistant/ASSISTANT_DESIGN.md` (commit `6228bad`) prior to Session 26 implementation.

| ID | Finding | Disposition | Rationale / Design Change |
|---|---|---|---|
| R1 | Packet construction lacked explicit summary statistics (`before_median` / `after_median` / `delta`) and concrete size caps (`max_evidence_items`, `max_packet_chars`). | **Accepted** | Tighten Section 3 and Decision A2 to specify deterministic summary stats, surrounding rows, `source_ref`, and explicit packet size bounds before calling the model. |
| R2 | Validator Rule 2 (no invented numbers) risks false rejections on ISO timestamps (`2026`, `02`, `04`) or incident IDs (`001`) if regex scans unparsed strings. | **Accepted** | Refine Validator Rule 2 in Section 5 so numeric extraction ignores ISO timestamps and incident/evidence IDs, comparing numeric values against packet numbers within explicit rounding tolerance (`1e-4`). |
| R3 | Validator Rule 5 checked command/action wording only in `next_checks`, leaving `observations` or `hypotheses` potentially carrying command recommendations. | **Accepted** | Extend read-only / no-command validation in Section 5 across `observations`, `hypotheses`, and `next_checks`, and require `read_only is True` on every `next_checks` item. |
| R4 | Draft did not explicitly specify what happens when `health_check.py` returns `NO_DATA` or zero anomaly flags. | **Accepted** | Add explicit `NO_DATA` / zero-flag handling in Section 2 and Section 5: skip model invocation and display the deterministic `NO_DATA` / nominal state directly. |
| R5 | Cost estimate in Section 10 uses a `10 incidents/day` assumption with unverified per-token rate estimates (superseded by free-tools-only offline fallback in `capstone-v1.0`). | **Deferred** | Keep the `~1,300` tokens/call and `10 incidents/day` budget cap for design; record exact provider per-million token rates on implementation day in Session 26. |
