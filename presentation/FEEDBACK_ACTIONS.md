# Presentation Feedback & Action Plan (`presentation/FEEDBACK_ACTIONS.md`)

This log captures written review feedback received after the Session 36 presentation (`capstone-v1.2`). Per Session 36 guidelines:
- Every comment is triaged without argument into **`work`**, **`evidence`**, or **`presentation`**, with a clear decision (**`fix now`**, **`fix later`**, or **`disagree with a reason`**).
- Repository changes after presentation are released under a **new Git tag (`capstone-v1.3`)** while keeping the presented tag (`capstone-v1.2`) intact and reachable.

---

## 1. Full Review Comment Triage Table (Session 36 Review)

| # | Reviewer Comment | Category (`work` / `evidence` / `presentation`) | Decision (`fix now` / `fix later` / `disagree with a reason`) | Target Tag / Date | Done Criteria |
| --- | --- | --- | --- | --- | --- |
| 1 | demo screenshots are typed text, one command does not run | evidence | fix now | capstone-v1.3 | real run saved to demo_e3_output.txt, screenshots from a real terminal |
| 2 | slide 6 and QA 2 describe the removed slope rule | presentation | fix now | capstone-v1.3 | text matches thresholds.json and detector.py |
| 3 | credit for the E6 fix and 'caught every error' wording | presentation | fix now | capstone-v1.3 | slide 8, SELF_CHECK Q3 and QA 11 say review found it |
| 4 | resume claims: Walker 18-satellite, Chrony, CELESTA wording | evidence | fix now | capstone-v1.3 | each claim has a file or is deleted |
| 5 | NEXT_STEPS: .cs16 may not exist; same date on 3 tracks | work | fix now | capstone-v1.3 | file checked, dates staggered |
| 6 | instructor name in audit files; tag mapping not recorded | work | fix now | capstone-v1.3 | scan returns 0 |

---

## 2. Top 3 Priority Actions for Next Employer

1. **Priority 1 — Real Terminal Demonstration & Grounded Evidence (`evidence`):**
   - **Target Date:** `2026-12-03` (`capstone-v1.3`)
   - **Done Criteria:** Execute `presentation/demo_e3.py` in a fresh clone of the public repository, save raw unedited stdout to `presentation/demo_e3_output.txt`, capture genuine terminal screenshots in `presentation/demo_screenshots/`, and ensure captions quote only visible terminal output.
2. **Priority 2 — Single-Variable Outdoor LRPT Pass Capture (`work` + `evidence`):**
   - **Target Date:** `2026-12-10`
   - **Done Criteria:** Run offline `meteor_m2-x_lrpt_80k` check on the remaining local Session 23 `.cs16` file and execute one outdoor V-dipole pass holding the `FC0013` dongle and gain fixed, committing raw SatDump SNR/BER logs.
3. **Priority 3 — Closed-Loop `0.25 MB` Chunk Framing & Ground-Chain Retransmission (`work`):**
   - **Target Date:** `2026-12-24`
   - **Done Criteria:** Update `capstone/integration/downlink_budget.py` to enforce discrete `0.25 MB` framing and re-queue bytes corrupted during Stage 7 `ground_chain` bursts without altering frozen `ss32-freeze-r2` detector thresholds.
