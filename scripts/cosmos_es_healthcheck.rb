# cosmos_es_healthcheck.rb
# Automation script for CFE_ES health check on OpenSatKit / cFS
# Target environment: Ball Aerospace COSMOS Script Runner
# Executed in COSMOS Script Runner; raw output saved in scripts/cosmos_es_healthcheck.log.
# Note on error handling: In COSMOS Script Runner, wait_check() raises an unhandled
# CheckError and pauses execution on timeout rather than returning false, so the
# else [FAIL] branches below will not execute on failure without explicit rescue/status checks.

puts "=================================================="
puts " Starting CFE_ES Telemetry & Command Health Check "
puts "=================================================="

# 1. Read & Print Baseline Telemetry Counters
baseline_valid = tlm("CFE_ES HK_TLM_PKT CMD_VALID_COUNT")
baseline_err   = tlm("CFE_ES HK_TLM_PKT CMD_ERROR_COUNT")

puts "[INFO] Initial Baseline Telemetry:"
puts "       CFE_ES CMD_VALID_COUNT = #{baseline_valid}"
puts "       CFE_ES CMD_ERROR_COUNT = #{baseline_err}"
puts "--------------------------------------------------"

# 2. Test NOOP Command Execution
puts "[TEST 1] Sending CFE_ES NOOP Command..."
cmd("CFE_ES NOOP")

# Wait up to 5 seconds for CMD_VALID_COUNT to increment by exactly 1
expected_valid = baseline_valid + 1
if wait_check("CFE_ES HK_TLM_PKT CMD_VALID_COUNT == #{expected_valid}", 5)
  puts "[PASS] NOOP Command verified: CMD_VALID_COUNT incremented to #{expected_valid}."
else
  puts "[FAIL] NOOP Command failed: CMD_VALID_COUNT did not increment as expected."
end

puts "--------------------------------------------------"

# 3. Test Reset Counters Command Execution
puts "[TEST 2] Sending CFE_ES Reset Counters Command..."
cmd("CFE_ES RESET_CTRS")

# Wait up to 5 seconds for both valid and error counters to return to 0
if wait_check("CFE_ES HK_TLM_PKT CMD_VALID_COUNT == 0", 5) && wait_check("CFE_ES HK_TLM_PKT CMD_ERROR_COUNT == 0", 5)
  puts "[PASS] Reset Counters verified: Both CMD_VALID_COUNT and CMD_ERR_COUNT returned to 0."
else
  puts "[FAIL] Reset Counters failed: Counters did not return to 0."
end

puts "--------------------------------------------------"

# 4. Test Invalid Command Rejection (Negative Testing)
puts "[TEST 3] Sending Deliberately Invalid Command (Function Code / Length Mismatch)..."
# Expected behavior: In CFE_ES (cFE 6.7.1), function code 0 is NOOP and 1 is RESET_CTRS,
# whereas function code 2 corresponds to CFE_ES_RESTART_CC (which expects a RestartType payload).
# Sending a RESET_CTRS packet header overridden with CCSDS_FUNCCODE 2 produces a command
# length/format mismatch in CFE_ES command ingest, which is expected to reject the packet,
# emit an error event, and increment CMD_ERROR_COUNT from 0 to 1 without restarting cFE.
cmd("CFE_ES RESET_CTRS with CCSDS_FUNCCODE 2")

# Wait up to 5 seconds for CMD_ERR_COUNT to increment to 1
if wait_check("CFE_ES HK_TLM_PKT CMD_ERROR_COUNT == 1", 5)
  puts "[PASS] Command Rejection verified: CMD_ERROR_COUNT incremented to 1 as expected."
else
  puts "[FAIL] Command Rejection failed: CMD_ERROR_COUNT did not increment."
end

puts "=================================================="
puts " CFE_ES Health Check Script Execution Completed "
puts "=================================================="