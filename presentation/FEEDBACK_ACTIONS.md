# Presentation Feedback & Action Plan (`presentation/FEEDBACK_ACTIONS.md`)

This log captures written review feedback received after the Session 36 presentation. Per Session 36 guidelines:
- Every comment is triaged without argument into **`work`**, **`evidence`**, or **`presentation`**, with a clear decision (**`fix now`**, **`fix later`**, or **`disagree with a reason`**).
- Any repository change after presentation receives a **new Git tag** while keeping the presented tag (`capstone-v1.2`) intact and reachable.

---

## 1. Full Review Comment Triage Table

| # | Reviewer Comment | Category (`work` / `evidence` / `presentation`) | Decision (`fix now` / `fix later` / `disagree with a reason`) | Target Tag / Date | Done Criteria |
| --- | --- | --- | --- | --- | --- |
| 1 | *(Pending instructor written feedback after Session 36 submission)* | — | — | — | — |

---

## 2. Top 3 Priority Actions for Next Employer

*(To be populated immediately upon receiving instructor review feedback; pre-staged with the highest-leverage engineering items from `LIMITATIONS.md` if no higher-priority review fixes supersede them.)*

1. **Priority 1 — Offline Re-Decode & Single-Variable Outdoor LRPT Test (`work` + `evidence`):**
   - **Target Date:** `2026-12-10`
   - **Done Criteria:** Re-decode archived `satops-pipeline/evidence/unattended_run_1/capture_METEOR-M2_3_20261121T020850Z.log` `.cs16` baseband with `meteor_m2-x_lrpt_80k` and record raw SatDump SNR/BER output; if still `NOSYNC`, execute one outdoor V-dipole pass holding the `FC0013` dongle and gain fixed and commit the raw log under a new tag.
2. **Priority 2 — Closed-Loop Chunk Framing & Ground-Chain Retransmission (`work`):**
   - **Target Date:** `2026-12-20`
   - **Done Criteria:** Update `capstone/integration/downlink_budget.py` to enforce discrete `0.25 MB` chunk framing (`32` chunks per `8.0 MB` image) and re-queue bytes corrupted during Stage 7 `ground_chain` bursts, verified by new unit tests without altering frozen `ss32-freeze-r2` detector thresholds.
3. **Priority 3 — Multi-Frame Real CubeSat Beacon Benchmark (`evidence`):**
   - **Target Date:** `2027-01-10`
   - **Done Criteria:** Decode at least `20` consecutive AX.25/CCSDS beacon frames from a public SatNOGS CubeSat observation into CSV and run `telemetry-dashboard/status.py` and `detector.py` against empirical channel statistics.
