# Six-Month Roadmap & Next Steps (`presentation/NEXT_STEPS.md`)

## Six-Month Professional Direction (December 2026 – June 2027)

Over the next six months, my goal is to transition from simulated ground-segment engineering into a **Satellite Operations Engineer / Ground-Segment Systems Engineer** role by replacing every `simulated` and `placeholder` assumption in this capstone with live RF observations, standard CCSDS/AX.25 telemetry frames, and closed-loop ground-station software.

---

## Three Concrete Action Tracks

### 1. Real RF & CubeSat Beacon Data (Closing the `0/8` Live Decode Gap)
- **Why it matters:** All spacecraft telemetry in the Capstone chain is currently `simulated`, and our `8` live METEOR-M2 3/M2 4 captures yielded `0/8` decoded LRPT frames (`LIMITATIONS.md`).
- **First step this week:** Run an offline re-decode on the existing `satops-pipeline/evidence/unattended_run_1/` `.cs16` baseband recording (`METEOR-M2_3_20261121T020850Z`) using SatDump's `meteor_m2-x_lrpt_80k` pipeline to separate symbol-rate mismatch from indoor whip antenna SNR limits, and download one multi-frame AX.25 CubeSat observation from SatNOGS to decode end-to-end.
- **Check date:** `2026-12-10` (Done when raw SatDump re-decode SNR/BER logs and decoded SatNOGS AX.25 frame outputs are committed in a new verification note).

### 2. Space Communication Standards & Flight-Ground Protocols (`CCSDS`, `AX.25`, `cFS` / `COSMOS`)
- **Why it matters:** Real ground segments rely on standardized CCSDS Space Packet / Telemetry Transfer Frame framing, CRC-16/Reed-Solomon error correction, and structured command/telemetry databases rather than custom CSV contracts (`ARCHITECTURE.md`).
- **First step this week:** Map the `11`-column `DATA_CONTRACT.md` telemetry schema into a formal CCSDS Space Packet binary layout (`6`-byte primary header + secondary timestamp header) and write a Python parser unit test verifying packet framing and CRC validation.
- **Check date:** `2026-12-10` (Done when a prototype CCSDS packet encoder/decoder script passes round-trip byte verification tests locally).

### 3. Closed-Loop Downlink & Open-Source Ground-Segment Contribution
- **Why it matters:** Addressing the documented limitations in `LIMITATIONS.md` (`0.25 MB` discrete chunking, `ground_chain` burst retransmission, and `>= 80%` capture throttling) and contributing to open-source ground-station tools (`SatNOGS` / `Yamcs` / `OpenSatKit` documentation or tests) demonstrates production software discipline.
- **First step this week:** Open the issue/contribution guidelines for `satnogs-client` or `OpenSatKit` to identify one beginner-friendly documentation or test issue, and draft the unit test specification for discrete `0.25 MB` chunk framing in `capstone/integration/downlink_budget.py`.
- **Check date:** `2026-12-10` (Done when the `0.25 MB` chunking test spec is written and an upstream open-source issue is selected for a first pull request).
