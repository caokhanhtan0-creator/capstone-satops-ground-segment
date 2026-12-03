# Hardening tests H1-H10: runbook

Do these **after run 1 has ended** (2026-11-21 17:08 UTC) and the service is stopped. They need
the dongle, so they cannot run alongside the service.

Rules:

- Run everything in a **separate test folder**, never in the run folder:
  `export T=~/satops-htest` (a fresh `git worktree` of this branch, see step 0).
- **Never keep raw output in `/tmp`.** H1 reboots the machine and `/tmp` is cleared (run 1: every
  section of `logs/hardening_tests.log` said "not found after reboot; reconstructing"). Use
  `mkdir -p ~/htest_logs` and `tee ~/htest_logs/Hn.txt`, and do **H1 last**. Text you put in
  quotation marks in the report must be copied from a file, not recalled.
- Paste the **raw** output of each test into `logs/hardening_tests.log` under its heading, then
  write `Result: PASS` or `Result: FAIL`. A test with no raw output is not done.
- Fake passes come from `make_fake_schedule.py` and are passed with `--fake-schedule`. Never copy
  a fake schedule into `state/`.
- Exact SatDump/systemd messages can differ on your machine; what matters is the sidecar outcome
  and reason, and the supervisor log lines.

## 0. Set up the test folder

```bash
cd ~/dev/satops-internship && git fetch && git worktree add --detach ~/satops-htest origin/instructor-solution-24-r3
export T=~/satops-htest/satops-pipeline
cp ~/dev/satops-internship/satops-pipeline/config/config.json $T/config/config.json
cd $T && python3 -m pytest -q          # must pass before you start
```

Helper used below (prints the sidecar outcome of every pass in the test folder):

```bash
show() { for f in $T/passes/*/sidecar.json; do python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['pass_id'], d.get('outcome'), d.get('outcome_reasons'), d.get('raw_iq_bytes'), d.get('code_version'))" "$f"; done; }
```

## The tests

| ID | Fault | How to cause it | Expected |
|---|---|---|---|
| H1 | Reboot while waiting | Install the unit pointing at `$T` (edit `WorkingDirectory`/`ExecStart` in a copy), fake pass 10 min ahead via an `ExecStart` that adds `--fake-schedule <USER_HOME>/htest_h1.json`, `sudo reboot` | Service is up after boot (`systemctl show -p ActiveEnterTimestamp`), journal shows `Starting`, a `CAPTURE` line for the fake pass, sidecar outcome set. `uptime -s` proves the reboot. |
| H2 | `kill -9` during capture | Fake pass in 60 s, 120 s long; when `CAPTURE` appears, `kill -9 <supervisor pid>`; start the supervisor again | That pass `FAILED` `supervisor_restarted_mid_pass`, no `inflight_*.json` left, not captured twice |
| H3 | Network down during plan | `nmcli networking off`, start supervisor without `--fake-schedule`, wait for `PLAN`, `nmcli networking on` | Plan uses cached TLEs from `state/meteor.tle` (or `plan_error` if none); no crash |
| H4 | Dongle unplugged | Two fake passes 5 min apart; unplug before pass 1, replug between | Pass 1 `SKIPPED` `dongle_unavailable`, pass 2 runs without restart (already PASS in your log; redo on this code) |
| H5 | Disk full | `--min-free-gib 100000` with one fake pass | `SKIPPED` `insufficient_disk_space`, nothing written to `raw_baseband*` |
| H6 | Clock not synced | `sudo timedatectl set-ntp false` before a fake pass, `true` after | `SKIPPED` `host_clock_unsynced` |
| H7 | Back-to-back passes | `make_fake_schedule.py --count 2 --duration 60 --gap 15` | **Both** passes are captured (`raw_iq_bytes` > 0 for both, no `capture_runtime_error`) and decoded or failed on their merits; second trigger within a few seconds of its AOS minus margin. Before starting check `pgrep satdump` is empty and no other test is running (run 1: both passes died one second after capture start because the dongle was busy, and the test was still marked PASS) |
| H8 | Decoder hang | `--decode-cmd-override "sleep 400"` (above `decode_timeout_s` 300) | Decode killed after 300 s, `FAILED` `decoder_error`, **and a second pass whose AOS falls inside those 300 s is captured on time** (use `--count 2 --gap 30`; the proof is the second pass's `triggered_at_utc`) |
| H9 | Retention | Make a pass, then edit **only in the test folder** its `raw_iq_delete_after_utc` to the past; `python3 store.py --base-dir $T` | `.cs16` gone, `raw_iq_kept: false`; a pass not yet due keeps its file |
| H10 | Bad config edit | While waiting for a fake pass, write broken JSON into `config/config.json` | Log shows the error and the last valid config is used; pass still runs. **Every** pass in the folder must end with an outcome and a catalogue line (`review_run.py` row `One outcome` must be PASS); a sidecar with `outcome=None` is a failed test |

| H11 | Recorder stalls half way | `--capture-cmd-override "python3 -c \"import time; open('{out_file}','wb').write(b'x'*1000); time.sleep(600)\""` with one 3-minute fake pass and `capture_stall_s` 30 in the test config | Stopped after about 30 s, not at the end of the pass: `FAILED` `capture_stalled`, `raw_iq_bytes` 1000, `raw_baseband.cs16` present (partial), no `raw_baseband_tmp*`, retention fields set |

Example for H8:

```bash
python3 make_fake_schedule.py --out ~/htest_logs/h8_schedule.json --start-in 60 --duration 20 --count 2 --gap 30 --prefix H8_
python3 supervisor.py --base-dir $T --config $T/config/config.json --fake-schedule ~/htest_logs/h8_schedule.json \
    --decode-cmd-override "sleep 400" 2>&1 | tee ~/htest_logs/H8.txt     # Ctrl-C after both passes
show; tail -n 30 $T/logs/pipeline.log
```

After all ten, run the review on the test folder and paste that too:

```bash
python3 review_run.py --base-dir $T
```
