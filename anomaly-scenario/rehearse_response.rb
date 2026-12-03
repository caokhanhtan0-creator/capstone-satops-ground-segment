puts '====================================================='
puts '=== STARTING SESSION 19 CONTINGENCY REHEARSAL ==='
puts '====================================================='

# Centralized verification function: enforces strict CFE_ES command acceptance criteria.
# It RETURNS an abort reason (or nil when the check passes) instead of raising, because
# COSMOS Script Runner intercepts a raised exception and pauses for "Go", so a `rescue`
# around it never fires and cannot be used to test the abort logic.
def verify_noop(initial_valid, post_valid, initial_err, post_err)
  if post_err > initial_err
    return "ABORT: Command error counter incremented (#{initial_err} -> #{post_err})"
  elsif post_valid != initial_valid + 1
    return "ABORT: Valid command counter went #{initial_valid} -> #{post_valid}, expected +1"
  end
  nil
end

# ------------------------------------------------------------------------------
# STEP 1: Uplink Link Check (Harmless NOOP Verification with Real Telemetry)
# ------------------------------------------------------------------------------
puts "\n[STEP 1] Executing Uplink Link Check via CFE_ES NOOP..."
initial_cmd_cnt = tlm("CFE_ES HK_TLM_PKT CMD_VALID_COUNT")
initial_err_cnt = tlm("CFE_ES HK_TLM_PKT CMD_ERROR_COUNT")

puts "Pre-command Counters -> Valid: #{initial_cmd_cnt} | Error: #{initial_err_cnt}"

# Dispatch harmless NOOP telecommand
cmd('CFE_ES NOOP')

# Wait for telemetry packet downlink cycle
sleep(5)

post_cmd_cnt = tlm("CFE_ES HK_TLM_PKT CMD_VALID_COUNT")
post_err_cnt = tlm("CFE_ES HK_TLM_PKT CMD_ERROR_COUNT")

puts "Post-command Counters -> Valid: #{post_cmd_cnt} | Error: #{post_err_cnt}"

# Invoke centralized verification function on real telemetry
reason = verify_noop(initial_cmd_cnt, post_cmd_cnt, initial_err_cnt, post_err_cnt)
raise RuntimeError, reason if reason  # real abort: stop the procedure, do not continue commanding
puts "LINK CHECK SUCCESSFUL: Valid counter #{initial_cmd_cnt} -> #{post_cmd_cnt}, error counter unchanged."

# ==========================================
# STEP 2: BREAK-IT BRANCH (Procedure Abort Logic Matrix Test)
# ==========================================
puts "\n=== INITIATING BREAK-IT BRANCH (PROCEDURE ABORT LOGIC TEST) ==="
puts "Testing procedure abort response across multiple counter stagnation and fault injection cases..."

# Test matrix: [label, initial_valid, post_valid, initial_err, post_err, must_abort]
cases = [
  ['Control: Healthy NOOP (+1, no error)',       5, 6, 0, 0, false],
  ['Fault: Counter stagnant (no increment)',      5, 5, 0, 0, true],
  ['Fault: Counter jumped by 2',                  5, 7, 0, 0, true],
  ['Fault: Error counter incremented',            5, 6, 0, 1, true],
  ['Fault: Counter went backwards (reset)',       5, 0, 0, 0, true],
]

failures = 0
cases.each do |label, iv, pv, ie, pe, must_abort|
  reason = verify_noop(iv, pv, ie, pe)
  aborted = !reason.nil?
  puts "  [ABORT-REASON] #{reason}" if aborted
  ok = (aborted == must_abort)
  failures += 1 unless ok
  status_str = ok ? 'PASS' : 'FAIL'
  behavior_str = aborted ? 'aborted' : 'accepted'
  puts "  [#{status_str}] #{label} -> #{behavior_str} (expected #{must_abort ? 'abort' : 'accept'})"
end

if failures > 0
  raise RuntimeError, "BREAK-IT FAILED: #{failures} test case(s) behaved incorrectly."
else
  puts "BREAK-IT TEST PASSED: All abort logic guardrails verified successfully."
end

puts "\n====================================================="
puts '=== REHEARSAL PROCEDURE COMPLETED SUCCESSFULLY ==='
puts '======================================================='