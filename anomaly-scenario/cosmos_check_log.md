# COSMOS Link Check & Rehearsal Log - Session 19

## 1. Environment & Live Telemetry Verification
- **Target System:** OpenSatKit / Core Flight System (cFS)
- **Application Under Test:** Executive Services (`CFE_ES`)
- **Connection Status:** Active (Telemetry stream nominal, interface UDP 1234/1235)

## 2. Link Check Execution
- **Command Sent:** `CFE_ES NOOP`
- **Pre-Command Counter Values:**
  - Valid Command Count (`CMD_VALID_COUNT`): 1
  - Error Command Count (`CMD_ERROR_COUNT`): 0
- **Post-Command Counter Values:**
  - Valid Command Count (`CMD_VALID_COUNT`): 2
  - Error Command Count (`CMD_ERROR_COUNT`): 0
- **Delta:** Valid Count = +1, Error Count = 0
- **Verification Status:** PASS. Uplink and telemetry downlink loops confirmed operational.

## 3. Event Message Readback
- **App Name / Subsystem:** `CFE_ES`
- **Message Text:** `EVS Port1 42/2/CFE_ES 3: No-op command. Versions:cFE 6.7.1.0, OSAL 5.0.1.0, PSP 1.4.0.0`

## 4. Forced Abort Test ("Break-It Branch")
- **First attempt:** `verify_noop()` raised `RuntimeError` and the test used `rescue` to detect it. In COSMOS Script Runner this did NOT work: the runner intercepts the raised error and pauses for "Go", so the `rescue` never ran. 4 of 5 cases printed `[FAIL] ... accepted normally` and the script ended with `BREAK-IT FAILED`. The earlier claim that the exception was "trapped via rescue" was wrong.
- **Fix:** `verify_noop()` now returns an abort reason (or `nil`) instead of raising. The break-it branch checks the return value for five cases (healthy, stagnant counter, counter +2, error counter +1, counter reset). Only a real abort in Step 1 raises.
- **Re-run Execution:** The fixed `rehearse_response.rb` script was successfully executed in the COSMOS Script Runner. As recorded in the new raw log below, all 5 test cases completed successfully without any script runner pauses ("User pressed Go"), demonstrating 5 `[PASS]` lines and ending cleanly with `BREAK-IT TEST PASSED` and `REHEARSAL PROCEDURE COMPLETED SUCCESSFULLY`.

## 5. Raw Console Output (COSMOS Script Runner Log)
### 5.1. First run (failed: Script Runner paused for "Go")
```text
2026/10/30 18:35:18.569 (SCRIPTRUNNER): Starting script: rehearse_response.rb
2026/10/30 18:35:18.949 (rehearse_response.rb:1): =====================================================
2026/10/30 18:35:19.052 (rehearse_response.rb:2): === STARTING SESSION 19 CONTINGENCY REHEARSAL ===
2026/10/30 18:35:19.156 (rehearse_response.rb:3): =====================================================
2026/10/30 18:35:19.348 (rehearse_response.rb:18): 
2026/10/30 18:35:19.348 (rehearse_response.rb:18): [STEP 1] Executing Uplink Link Check via CFE_ES NOOP...
2026/10/30 18:35:19.653 (rehearse_response.rb:22): Pre-command Counters -> Valid: 1 | Error: 0
2026/10/30 18:35:19.771 (rehearse_response.rb:25): cmd("CFE_ES NOOP")
2026/10/30 18:35:25.075 (rehearse_response.rb:33): Post-command Counters -> Valid: 2 | Error: 0
2026/10/30 18:35:25.379 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 1 -> 2, error counter unchanged.
2026/10/30 18:35:25.476 (rehearse_response.rb:41): 
2026/10/30 18:35:25.476 (rehearse_response.rb:41): === INITIATING BREAK-IT BRANCH (PROCEDURE ABORT LOGIC TEST) ===
2026/10/30 18:35:25.583 (rehearse_response.rb:42): Testing procedure abort response across multiple counter stagnation and fault injection cases...
2026/10/30 18:35:26.382 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 5 -> 6, error counter unchanged.
2026/10/30 18:35:26.984 (rehearse_response.rb:67):   [PASS] Control: Healthy NOOP (+1, no error) -> accepted normally
2026/10/30 18:35:27.476 (rehearse_response.rb:10): ERROR: RuntimeError : ABORT: Valid command counter went 5 -> 5, expected +1
2026/10/30 18:35:40.911 (SCRIPTRUNNER): User pressed Go
2026/10/30 18:35:40.972 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 5 -> 5, error counter unchanged.
2026/10/30 18:35:41.567 (rehearse_response.rb:67):   [FAIL] Fault: Counter stagnant (no increment) -> accepted normally
2026/10/30 18:35:42.064 (rehearse_response.rb:10): ERROR: RuntimeError : ABORT: Valid command counter went 5 -> 7, expected +1
2026/10/30 18:35:46.706 (SCRIPTRUNNER): User pressed Go
2026/10/30 18:35:46.766 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 5 -> 7, error counter unchanged.
2026/10/30 18:35:47.359 (rehearse_response.rb:67):   [FAIL] Fault: Counter jumped by 2 -> accepted normally
2026/10/30 18:35:47.858 (rehearse_response.rb:8): ERROR: RuntimeError : ABORT: Command error counter incremented (0 -> 1)
2026/10/30 18:35:53.011 (SCRIPTRUNNER): User pressed Go
2026/10/30 18:35:53.171 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 5 -> 6, error counter unchanged.
2026/10/30 18:35:53.767 (rehearse_response.rb:67):   [FAIL] Fault: Error counter incremented -> accepted normally
2026/10/30 18:35:54.264 (rehearse_response.rb:10): ERROR: RuntimeError : ABORT: Valid command counter went 5 -> 0, expected +1
2026/10/30 18:35:56.472 (SCRIPTRUNNER): User pressed Go
2026/10/30 18:35:56.533 (rehearse_response.rb:12): LINK CHECK SUCCESSFUL: Valid counter 5 -> 0, error counter unchanged.
2026/10/30 18:35:57.133 (rehearse_response.rb:67):   [FAIL] Fault: Counter went backwards (reset) -> accepted normally
2026/10/30 18:35:57.324 (rehearse_response.rb:71): ERROR: RuntimeError : BREAK-IT FAILED: 4 test case(s) behaved incorrectly.
2026/10/30 18:36:01.728 (SCRIPTRUNNER): User pressed Go
2026/10/30 18:36:01.886 (rehearse_response.rb:76): 
2026/10/30 18:36:01.886 (rehearse_response.rb:76): =====================================================
2026/10/30 18:36:01.986 (rehearse_response.rb:77): === REHEARSAL PROCEDURE COMPLETED SUCCESSFULLY ===
2026/10/30 18:36:02.086 (rehearse_response.rb:78): =======================================================
2026/10/30 18:36:02.089 (SCRIPTRUNNER): Script completed: rehearse_response.rb
```

### 5.2. Re-run after the fix (passed, no Go pause)
```text
2026/11/02 16:32:20.817 (SCRIPTRUNNER): Starting script: rehearse_response.rb
2026/11/02 16:32:20.948 (rehearse_response.rb:1): =====================================================
2026/11/02 16:32:21.050 (rehearse_response.rb:2): === STARTING SESSION 19 CONTINGENCY REHEARSAL ===
2026/11/02 16:32:21.145 (rehearse_response.rb:3): =====================================================
2026/11/02 16:32:21.351 (rehearse_response.rb:21): 
2026/11/02 16:32:21.351 (rehearse_response.rb:21): [STEP 1] Executing Uplink Link Check via CFE_ES NOOP...
2026/11/02 16:32:21.648 (rehearse_response.rb:25): Pre-command Counters -> Valid: 0 | Error: 0
2026/11/02 16:32:21.744 (rehearse_response.rb:28): cmd("CFE_ES NOOP")
2026/11/02 16:32:27.082 (rehearse_response.rb:36): Post-command Counters -> Valid: 1 | Error: 0
2026/11/02 16:32:27.583 (rehearse_response.rb:41): LINK CHECK SUCCESSFUL: Valid counter 0 -> 1, error counter unchanged.
2026/11/02 16:32:27.678 (rehearse_response.rb:46): 
2026/11/02 16:32:27.678 (rehearse_response.rb:46): === INITIATING BREAK-IT BRANCH (PROCEDURE ABORT LOGIC TEST) ===
2026/11/02 16:32:27.774 (rehearse_response.rb:47): Testing procedure abort response across multiple counter stagnation and fault injection cases...
2026/11/02 16:32:29.079 (rehearse_response.rb:67):   [PASS] Control: Healthy NOOP (+1, no error) -> accepted (expected accept)
2026/11/02 16:32:29.679 (rehearse_response.rb:63):   [ABORT-REASON] ABORT: Valid command counter went 5 -> 5, expected +1
2026/11/02 16:32:30.084 (rehearse_response.rb:67):   [PASS] Fault: Counter stagnant (no increment) -> aborted (expected abort)
2026/11/02 16:32:30.687 (rehearse_response.rb:63):   [ABORT-REASON] ABORT: Valid command counter went 5 -> 7, expected +1
2026/11/02 16:32:31.083 (rehearse_response.rb:67):   [PASS] Fault: Counter jumped by 2 -> aborted (expected abort)
2026/11/02 16:32:31.682 (rehearse_response.rb:63):   [ABORT-REASON] ABORT: Command error counter incremented (0 -> 1)
2026/11/02 16:32:32.084 (rehearse_response.rb:67):   [PASS] Fault: Error counter incremented -> aborted (expected abort)
2026/11/02 16:32:32.690 (rehearse_response.rb:63):   [ABORT-REASON] ABORT: Valid command counter went 5 -> 0, expected +1
2026/11/02 16:32:33.093 (rehearse_response.rb:67):   [PASS] Fault: Counter went backwards (reset) -> aborted (expected abort)
2026/11/02 16:32:33.286 (rehearse_response.rb:73): BREAK-IT TEST PASSED: All abort logic guardrails verified successfully.
2026/11/02 16:32:33.392 (rehearse_response.rb:76): 
2026/11/02 16:32:33.392 (rehearse_response.rb:76): =====================================================
2026/11/02 16:32:33.492 (rehearse_response.rb:77): === REHEARSAL PROCEDURE COMPLETED SUCCESSFULLY ===
2026/11/02 16:32:33.586 (rehearse_response.rb:78): =======================================================
2026/11/02 16:32:33.597 (SCRIPTRUNNER): Script completed: rehearse_response.rb
```
