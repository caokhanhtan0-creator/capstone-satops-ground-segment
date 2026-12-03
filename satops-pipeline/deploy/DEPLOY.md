# Deploying the pipeline for an unattended run

The service must not run from the folder you develop in. During `unattended-run-1`
the unit pointed at `~/dev/satops-internship/satops-pipeline`, and the pytest logs
committed on 2026-11-20 were run from that same folder after checking out `ss23` and
`ss24`. The running process keeps the code it started with, but any crash restart or
reboot would load whatever branch was checked out at that moment.

## One-time setup (run 2 onward)

```bash
cd ~/dev/satops-internship
git tag unattended-run-2            # on the commit you tested
git worktree add --detach ~/satops-run unattended-run-2
mkdir -p ~/satops-run/satops-pipeline/config
cp satops-pipeline/config/config.json ~/satops-run/satops-pipeline/config/config.json
sudo cp ~/satops-run/satops-pipeline/deploy/satops-pipeline.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now satops-pipeline
```

## Rules during the run

- Do all branch switching, testing and editing in `~/dev/satops-internship` only.
- Do not run `git checkout`, `git pull` or `git merge` inside `~/satops-run`.
- If the supervisor logs `WARNING: code on disk is now ...`, the service folder was
  changed. Write it in `INTERVENTIONS.md` with the time.

## Checks to paste into UNATTENDED_RUN.md

```bash
git -C ~/satops-run rev-parse HEAD
systemctl show satops-pipeline -p ActiveEnterTimestamp -p NRestarts -p ExecMainStartTimestamp
journalctl -u satops-pipeline --since "<run start>" | grep -E "Starting|Stopped|code on disk"
```


## End of a run: collect first, then restart

Run 1's `schedule_at_end.json` and `RUN_END.txt` were taken after the service had been restarted
and a new plan had overwritten `state/schedule.json`. Order for the end of a run:

1. `sudo systemctl stop satops-pipeline` and note the time.
2. `collect_run.sh` (read-only copy plus `review_run.py`). The supervisor now also keeps
   `logs/schedules/schedule_<UTC>.json` after every plan, so the schedule at any moment is on disk.
3. Only then restart the service or run `plan.py`.
4. In the report, say what each collected file is and when it was produced.
