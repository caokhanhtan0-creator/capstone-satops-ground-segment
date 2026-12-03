# Six-Month Roadmap & Next Steps (`presentation/NEXT_STEPS.md`)

## Six-Month Professional Direction (December 2026 – June 2027)

Over the next six months, my goal is to transition from simulated ground-segment engineering into a **Satellite Operations Engineer / Ground-Segment Systems Engineer** role by replacing every `simulated` and `placeholder` assumption in this capstone with live RF observations, standard CCSDS/AX.25 telemetry frames, and closed-loop ground-station software. The three tracks below are staggered one per week so each milestone receives focused execution and verification.

---

## Three Staggered Action Tracks (One Per Week)

### Track 1 (Week 1) — Real RF & CubeSat Beacon Data (Closing the `0/8` Live Decode Gap)
- **Why it matters:** All spacecraft telemetry in the Capstone chain is currently `simulated`, and our `8` live METEOR-M2 3/M2 4 captures yielded `0/8` decoded LRPT frames (`LIMITATIONS.md`). Disk verification confirms that the Session 24 `.cs16` baseband files were pruned by retention (only `.log`/`.txt`/`.json` files remain in `satops-pipeline/evidence/unattended_run_1/`, with zero `.cs16` files in the repository), while one local Session 23 `.cs16` capture (`METEOR-M2_4_20261119T065204Z/raw_baseband.cs16`, `3.9 GB`, outside Git) remains on disk.
- **First step (Week of `2026-12-03`):** Run an offline SatDump re-decode test with `meteor_m2-x_lrpt_80k` on the remaining local Session 23 `.cs16` file, and capture one new single-variable outdoor pass replacing only the indoor whip with a horizontal V-dipole antenna while holding the `FC0013` dongle and gain fixed.
- **Check date:** `2026-12-10` (Done when raw SatDump SNR/BER and CADU frame logs from the outdoor pass are committed under a new verification note).

### Track 2 (Week 2) — Space Communication Standards (`CCSDS`, `AX.25`, `cFS` / `COSMOS`)
- **Why it matters:** Real ground segments rely on standardized CCSDS Space Packet / Telemetry Transfer Frame framing, CRC-16/Reed-Solomon error correction, and structured command/telemetry databases rather than custom CSV contracts (`ARCHITECTURE.md`).
- **First step (Week of `2026-12-11`):** Map the `11`-column `DATA_CONTRACT.md` telemetry schema into a formal CCSDS Space Packet binary layout (`6`-byte primary header + secondary timestamp header) and write a Python parser unit test verifying packet framing and CRC validation.
- **Check date:** `2026-12-17` (Done when a prototype CCSDS packet encoder/decoder script passes round-trip byte verification tests locally).

### Track 3 (Week 3) — Closed-Loop Downlink & Open-Source Ground-Segment Contribution
- **Why it matters:** Addressing the documented limitations in `LIMITATIONS.md` (`0.25 MB` discrete chunking, `ground_chain` burst retransmission, and `>= 80%` capture throttling) and contributing to open-source ground-station tools (`SatNOGS` / `OpenSatKit` documentation or tests) demonstrates production software discipline.
- **First step (Week of `2026-12-18`):** Draft the unit test specification for discrete `0.25 MB` chunk framing (`32` chunks per `8.0 MB` image) in `capstone/integration/downlink_budget.py`, and select one beginner-friendly documentation or test issue in `satnogs-client` or `OpenSatKit` for a first pull request.
- **Check date:** `2026-12-24` (Done when the `0.25 MB` chunking test spec is written and an upstream open-source issue is selected).
