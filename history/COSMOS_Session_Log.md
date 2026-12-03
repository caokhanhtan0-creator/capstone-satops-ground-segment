# Session 11 Operation Log: COSMOS & OpenSatKit Applied Exercises

**Date:** September 22, 2026  
**Environment:** OpenSatKit / NASA core Flight System (cFS) / 42 Simulator / Ball Aerospace COSMOS  
**Repository:** `satops-internship`  

---

## 1. Initial Environment Check-in & Baseline Telemetry

* **cFS & 42 Simulator Status:** Successfully launched OpenSatKit simulation suite. Dynamic orbit and attitude parameters updating smoothly over local UDP interface.
* **COSMOS Server:** Command and Telemetry Server connected to local cFS bridge apps (`KIT_TO` / `KIT_CI`).
* **Baseline Telemetry Readings (`CFE_ES` Housekeeping):**
  * `CMD_VALID_COUNT`: `0`
  * `CMD_ERROR_COUNT`: `0`
* **Telemetry Monitoring Observations:**
  * Opened Telemetry Viewer for the 42 Simulator interface application.
  * Observed continuous real-time updates for spacecraft pitch, roll, and yaw angles, confirming active physics propagation from the 42 engine rather than static values.
  * Plotted telemetry values using Telemetry Grapher to observe smooth trend lines representing simulated orbital dynamic changes.

---

## 2. Command Execution & Verification Log

### Command 1: `CFE_ES NOOP`
* **Action:** Selected target `CFE_ES` in COSMOS Command Sender and transmitted the `NOOP` command.
* **Observed Response:**
  * `CMD_VALID_COUNT` incremented from `0` to `1`.
  * `CMD_ERROR_COUNT` remained `0`.
* **Event Message (`CFE_EVS` Log):** `EVS Port1 42/2/CFE_ES 3: No-op command. Versions:cFE 6.7.1.0, OSAL 5.0.1.0, PSP 1.4.0.0`
* **Verification Outcome:** Passed (Verification loop confirmed via valid command counter increment and matching informational event message).

### Command 2: `CFE_ES Reset Counters`
* **Action:** Transmitted the `RESET_CTRS` command to `CFE_ES`.
* **Observed Response:**
  * `CMD_VALID_COUNT` reset from `1` to `0`.
  * `CMD_ERROR_COUNT` remained `0`.
* **Event Message (`CFE_EVS` Log):** `EVS Port1 42/2/CFE_ES 4: Reset Counters command`
* **Verification Outcome:** Passed (Housekeeping telemetry counters successfully re-initialized to zero).

### Command 3: Deliberately Invalid Command (Negative Test)
* **Action:** Constructed and transmitted a command with an invalid/unrecognized CCSDS_FUNCCODE targeted at `CFE_ES`.
* **Observed Response:**
  * `CMD_VALID_COUNT` remained `0`.
  * `CMD_ERROR_COUNT` incremented from `0` to `1`.
* **Event Message (`CFE_EVS` Log):** `EVS Port1 42/2/CFE_ES 23: Invalid cmd length: ID = 0x1806, CC = 2, Exp LEn = 10, Len = 8`
* **Verification Outcome:** Passed (Flight software validation checks properly intercepted the invalid opcode, rejected execution, and incremented the error counter).

---

## 3. Self-Check Answers

### Question 1: In your own words, what is the difference between watching a telemetry number change and actually verifying a command worked? Why isn't the first one enough on its own?
* **Answer:** Watching a telemetry number change simply proves that the downlink data stream is active and updating. It does not prove that a specific command caused that change (it could be natural orbital dynamics, environmental noise, or unrelated system processes). True command verification requires closing the verification loop: confirming that the app's valid command counter (`CMD_VALID_COUNT`) incremented, receiving a corresponding `CFE_EVS` confirmation event message, and observing the expected target state parameter transition to its new intended value.

### Question 2: Why does CFE_ES (or any cFS app) keep two separate counters - one for valid commands, one for errors - instead of a single combined counter?
* **Answer:** Maintaining two distinct counters provides immediate operational visibility into command integrity and path health. A single counter cannot distinguish between successful executions and failed command attempts. Separate counters allow operators to verify that a command was accepted (`CMD_VALID_COUNT + 1`) or instantly detect uplink degradation, malformed packets, or rejected opcodes (`CMD_ERROR_COUNT + 1`).

### Question 3: When you sent a deliberately bad command in Exercise 2, what specifically told you it was rejected, and how does that map back to the command validation checks described in Session 10?
* **Answer:** The rejection was confirmed by two distinct telemetry indicators: `CMD_ERROR_COUNT` incremented by 1 while `CMD_VALID_COUNT` remained unchanged, and an `ERROR` event message was logged in `CFE_EVS` explicitly identifying the bad command code. This directly maps to the command validation layer described in Session 10, where flight software verifies packet checksums, length fields, and opcodes before allowing execution in order to protect vehicle health.
