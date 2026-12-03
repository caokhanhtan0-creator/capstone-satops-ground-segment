#!/usr/bin/env python3
"""End-to-end Capstone Integration Runner (Session 33).

Connects existing repository components through narrow CSV/JSON interfaces:
  Stage 1: Stand-in TLE config & staleness check (REQ-C2)
  Stage 2: Pass window prediction (predict_capstone_windows.py)
  Stage 3: Conflict-free scheduling (adapters/scheduler_adapter.py -> fleet-scheduling/scheduler.py)
  Stage 4: Ground network digital twin (adapters/twin_adapter.py -> ground-network-twin/twin.py)
  Stage 5: Priority downlink queue (downlink_budget.py, housekeeping first, REQ-O2)
  Stage 6: Per-pass simulated telemetry generation (capstone/telemetry/make_data.py)
  Stage 7: Anomaly detector, dashboard status/freshness, and no-key assistant summary
  Stage 8: Manifest & structured summary output (writes manifest.json even on stage failure)
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
INT_DIR = Path(__file__).resolve().parent
TLM_DIR = REPO_ROOT / "capstone" / "telemetry"
DASH_DIR = REPO_ROOT / "telemetry-dashboard"
ASST_DIR = REPO_ROOT / "anomaly-assistant"

for p in (INT_DIR, REPO_ROOT, ASST_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from adapters.scheduler_adapter import run_scheduler_adapter  # noqa: E402
from adapters.twin_adapter import run_twin_adapter  # noqa: E402
from capstone.telemetry.detector import classify_domain, detect_telemetry  # noqa: E402
from capstone.telemetry.make_data import write_case  # noqa: E402
from client import build_no_key_fallback  # noqa: E402
from downlink_budget import (  # noqa: E402
    DEFAULT_EFFICIENCY,
    DEFAULT_RATE_KBPS,
    run_downlink_budget_from_csv,
)
from predict_capstone_windows import build_standin_tle, predict_windows  # noqa: E402
from validate import validate_reply  # noqa: E402

STAGE_ORDER = [
    "stage1_tle",
    "stage2_windows",
    "stage3_schedule",
    "stage4_twin",
    "stage5_downlink",
    "stage6_telemetry",
    "stage7_detector_dashboard",
]


MIN_DELIVERED_ROWS = 10  # a dump of fewer rows cannot show a trend; fail closed instead


def _parse_iso_utc(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00")).astimezone(timezone.utc)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def _load_dashboard_status_module():
    spec = importlib.util.spec_from_file_location("dash_status_mod", DASH_DIR / "status.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load telemetry-dashboard/status.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _evaluate_dashboard_on_telemetry(
    csv_path: Path,
    *,
    now_utc: datetime | None = None,
    flag_count: int = 0,
) -> dict[str, Any]:
    """Dashboard view of the DELIVERED rows.

    now_utc is the time the operator looks at the screen (default: the newest row, i.e. age 0).
    flag_count is the number of detector flags in the delivered rows. The dashboard only
    looks at the newest row, so a burst that has already ended would show green; an
    unresolved detector flag must never be shown as all-green (Session 15 rule).
    """
    status_mod = _load_dashboard_status_module()
    limits = json.loads((DASH_DIR / "limits.json").read_text(encoding="utf-8"))
    with csv_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"Telemetry CSV is empty: {csv_path}")

    latest_row = rows[-1]
    latest_ts_raw = latest_row.get("timestamp_utc", "").strip()
    latest_dt = pd.Timestamp(datetime.fromisoformat(latest_ts_raw.replace("Z", "+00:00")).replace(tzinfo=None))
    now_dt = latest_dt if now_utc is None else pd.Timestamp(now_utc.astimezone(timezone.utc).replace(tzinfo=None))
    fresh_state, age_s = status_mod.freshness_state(latest_dt, now_dt)

    capstone_channels = (
        "batt_v",
        "bus_current_a",
        "panel_temp_c",
        "bus_temp_c",
        "attitude_rate_dps",
        "rssi_dbm",
        "reset_count",
        "uptime_s",
    )
    severity_rank = {"OUT_OF_RANGE": 1, "MARGINAL": 2, "NO_DATA": 3, "OK": 4}
    worst_status = "OK"
    for ch in capstone_channels:
        st = status_mod.get_status(ch, latest_row.get(ch), limits)
        if severity_rank[st] < severity_rank[worst_status]:
            worst_status = st

    latest_level, banner_text = status_mod.overall_banner(worst_status, fresh_state)
    level = latest_level
    if flag_count > 0 and level in ("success", "info"):
        level = "warning"
        banner_text = (
            f"DETECTOR FLAGGED {flag_count} EVENT(S) IN THIS PASS - latest row looks nominal, "
            "review the flags before treating the spacecraft as healthy"
        )
    if fresh_state == "STALE" and level == "success":
        # telemetry-dashboard/status.py keeps the banner green on STALE (the freshness bar shows it);
        # for the capstone run an old dump must not read as "all systems OK".
        level = "warning"
        banner_text = f"DATA STALE ({int(age_s)} s old) - do not treat the last values as current"
    return {
        "worst_channel_status": worst_status,
        "dashboard_freshness": fresh_state,
        "freshness_age_s": age_s,
        "dashboard_latest_row_level": latest_level,
        "dashboard_overall_level": level,
        "dashboard_banner": banner_text,
    }


def _build_assistant_no_key_summary(
    pass_id: str,
    telemetry_csv: Path,
    flags: list[dict[str, Any]],
    domain: str,
    first_reasons: list[str],
    dash_info: dict[str, Any],
) -> dict[str, Any]:
    with telemetry_csv.open("r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    last_line = max(2, len(lines))
    first_ts = flags[0]["timestamp_utc"] if flags else "2026-11-27T00:00:00Z"
    last_ts = flags[-1]["timestamp_utc"] if flags else "2026-11-27T03:59:00Z"

    if domain == "ground_chain":
        detail = (
            f"Pass {pass_id} simulated telemetry flagged {len(flags)} ground_chain events "
            f"(first reason: {', '.join(first_reasons)}). Ground-link degradation isolated to ground_chain; no spacecraft fault."
        )
    elif domain == "spacecraft":
        detail = (
            f"Pass {pass_id} simulated telemetry flagged {len(flags)} spacecraft anomaly events "
            f"(first reason: {', '.join(first_reasons)}; dashboard status {dash_info['worst_channel_status']})."
        )
    else:
        detail = f"Pass {pass_id} simulated telemetry completed with 0 anomaly flags and status {dash_info['worst_channel_status']}."

    rel_csv = str(telemetry_csv)
    packet = {
        "incident_id": f"CAPSTONE-{pass_id}",
        "built_at_utc": last_ts,
        "newest_row_utc": last_ts,
        "data_age_s": 0,
        "stale_limit_s": 3600,
        "limits": {"max_evidence_items": 6, "max_packet_chars": 4000},
        "window": {"start_utc": first_ts, "end_utc": last_ts},
        "evidence": [
            {
                "id": "E1",
                "kind": "ground" if domain == "ground_chain" else "status",
                "check": "capstone_detector",
                "channel": "rssi_dbm" if domain == "ground_chain" else "batt_v",
                "detector_status": dash_info["worst_channel_status"],
                "detail": detail,
                "source_ref": f"{rel_csv}:2-{last_line}",
            }
        ],
        "not_available": ["real flight telemetry (simulated capstone pass data)"],
    }
    reply = build_no_key_fallback(packet)
    val = validate_reply(reply, packet)
    return {
        "mode": "no_key_fallback",
        "validator_accepted": bool(val["accepted"]),
        "reply": reply,
    }


def run_pipeline(
    *,
    run_id: str = "nominal_raan45_s11",
    out_base: Path | None = None,
    raan_deg: float = 45.0,
    tle_age_hours: float = 6.0,
    stale_limit_hours: float = 48.0,
    outages: list[dict[str, Any]] | None = None,
    downlink_rate_kbps: float = DEFAULT_RATE_KBPS,
    downlink_efficiency: float = DEFAULT_EFFICIENCY,
    telemetry_seed: int = 11,
    telemetry_normal_only: bool = True,
    telemetry_fault_family: str | None = None,
    telemetry_onset_step: int | None = None,
    inject_missing_windows_before_schedule: bool = False,
    viewed_after_s: float = 0.0,
) -> dict[str, Any]:
    base_dir = out_base if out_base is not None else (INT_DIR / "out")
    run_dir = base_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    stages_records: list[dict[str, Any]] = [
        {
            "stage": st,
            "status": "NOT_RUN",
            "started_utc": None,
            "finished_utc": None,
            "output_file": None,
            "detail": "",
        }
        for st in STAGE_ORDER
    ]
    stage_idx = {st: i for i, st in enumerate(STAGE_ORDER)}
    stages_by_name: dict[str, Any] = {st: {"status": "NOT_RUN"} for st in STAGE_ORDER}

    manifest: dict[str, Any] = {
        "run_id": run_id,
        "data_type": "simulated",
        "git_commit": _git_commit(),
        "tle_file": str(run_dir / "standin_tle_config.json"),
        "seeds": {
            "raan_deg": float(raan_deg),
            "tle_age_hours": float(tle_age_hours),
            "telemetry_seed": int(telemetry_seed),
            "telemetry_normal_only": bool(telemetry_normal_only),
        },
        "stages": stages_records,
        "outcome": "FAILED",
        "failed_stage": None,
        "failure_reason": None,
    }

    def write_manifest() -> None:
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    current_stage = "stage1_tle"
    try:
        # Stage 1: Stand-in TLE config & staleness check
        current_stage = "stage1_tle"
        t0 = _utc_now()
        # Fail closed: an unknown or impossible TLE age must never read as "fresh".
        if not math.isfinite(float(tle_age_hours)) or float(tle_age_hours) < 0.0:
            raise ValueError(f"tle_age_hours must be a finite number >= 0, got {tle_age_hours!r}")
        tle_cfg = build_standin_tle(
            raan_deg=raan_deg,
            tle_age_hours=tle_age_hours,
            stale_limit_hours=stale_limit_hours,
        )
        tle_stale = float(tle_cfg["tle_age_hours"]) > float(tle_cfg["stale_limit_hours"])
        tle_cfg["tle_stale"] = tle_stale
        tle_path = run_dir / "standin_tle_config.json"
        tle_path.write_text(json.dumps(tle_cfg, indent=2) + "\n", encoding="utf-8")
        s1_info = {
            "status": "PASSED",
            "tle_name": tle_cfg["tle_name"],
            "tle_age_hours": tle_cfg["tle_age_hours"],
            "stale_limit_hours": tle_cfg["stale_limit_hours"],
            "tle_stale": tle_stale,
        }
        stages_by_name[current_stage] = s1_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": tle_path.name,
            "detail": f"tle_age={tle_age_hours}h, stale={tle_stale}",
        })

        # Stage 2: Pass windows prediction
        current_stage = "stage2_windows"
        t0 = _utc_now()
        win_csv = run_dir / "windows_capstone_simulated.csv"
        win_summary = predict_windows(tle_cfg, win_csv)
        if win_summary["total_passes"] <= 0:
            raise RuntimeError("Stage 2 produced zero pass windows")
        s2_info = {"status": "PASSED", **win_summary}
        stages_by_name[current_stage] = s2_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": win_csv.name,
            "detail": f"passes={win_summary['total_passes']}, contact_min={win_summary['total_contact_min']}",
        })

        if inject_missing_windows_before_schedule:
            win_csv.unlink()

        # Stage 3: Conflict-free schedule
        current_stage = "stage3_schedule"
        t0 = _utc_now()
        sched_json = run_dir / "schedule_simulated.json"
        sched_summary = run_scheduler_adapter(win_csv, sched_json, epoch_utc=str(tle_cfg["window_start_utc"]), tle_stale=tle_stale)
        s3_info = {"status": "PASSED", **sched_summary}
        stages_by_name[current_stage] = s3_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": sched_json.name,
            "detail": f"policy={sched_summary['policy']}, served={sched_summary['served_count']}",
        })

        # Stage 4: Ground network digital twin
        current_stage = "stage4_twin"
        t0 = _utc_now()
        passes_csv = run_dir / "twin_passes_simulated.csv"
        event_log_json = run_dir / "twin_event_log_simulated.json"
        twin_summary = run_twin_adapter(
            win_csv,
            sched_json,
            passes_csv,
            event_log_json,
            epoch_utc=str(tle_cfg["window_start_utc"]),
            outages=outages,
        )
        s4_info = {"status": "PASSED", **twin_summary}
        stages_by_name[current_stage] = s4_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": passes_csv.name,
            "detail": f"completed={twin_summary['completed_count']}, failed={twin_summary['failed_count']}",
        })

        # Stage 5: Priority downlink queue (housekeeping first, REQ-O2)
        current_stage = "stage5_downlink"
        t0 = _utc_now()
        dl_json = run_dir / "downlink_queue_simulated.json"
        dl_summary = run_downlink_budget_from_csv(
            passes_csv,
            dl_json,
            rate_kbps=downlink_rate_kbps,
            efficiency=downlink_efficiency,
        )
        s5_info = {"status": "PASSED", **dl_summary}
        stages_by_name[current_stage] = s5_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": dl_json.name,
            "detail": (
                f"hk_delivered={dl_summary['hk_delivered_mb']}MB, "
                f"payload_delivered={dl_summary['payload_delivered_mb']}MB, "
                f"backlog={dl_summary['payload_backlog_mb']}MB"
            ),
        })

        # Stage 6: Per-pass simulated telemetry generation
        current_stage = "stage6_telemetry"
        t0 = _utc_now()
        with passes_csv.open("r", encoding="utf-8") as f:
            pass_rows = list(csv.DictReader(f))
        completed_passes = [r for r in pass_rows if r.get("state") == "COMPLETED"]
        if not completed_passes:
            raise RuntimeError("No COMPLETED passes available for telemetry replay")

        # The spacecraft records a trace onboard. Only the rows recorded up to LOS of the pass that
        # carries the dump reach the ground; rows recorded later are NOT received (store-and-forward).
        trace_csv = run_dir / "onboard_trace_simulated.csv"
        key_dir = Path("/tmp/capstone_telemetry_keys")
        write_case(
            seed=telemetry_seed,
            family=telemetry_fault_family,
            onset=telemetry_onset_step,
            normal=telemetry_normal_only,
            out_csv=trace_csv,
            key_dir=key_dir,
        )
        with trace_csv.open("r", encoding="utf-8", newline="") as f:
            trace_reader = csv.DictReader(f)
            trace_fields = list(trace_reader.fieldnames or [])
            trace_rows = list(trace_reader)
        trace_ts = [_parse_iso_utc(r["timestamp_utc"]) for r in trace_rows]
        earliest_los = trace_ts[0] + timedelta(seconds=60 * MIN_DELIVERED_ROWS)
        chosen_pass = None
        for cand in completed_passes:
            if _parse_iso_utc(cand["end_utc"]) >= earliest_los:
                chosen_pass = cand
                break
        if chosen_pass is None:
            raise RuntimeError(
                f"No COMPLETED pass ends late enough to deliver at least {MIN_DELIVERED_ROWS} rows of the onboard trace"
            )
        chosen_pass_id = chosen_pass["pass_id"]
        pass_aos = _parse_iso_utc(chosen_pass["start_utc"])
        pass_los = _parse_iso_utc(chosen_pass["end_utc"])
        delivered_rows = [r for r, t in zip(trace_rows, trace_ts) if t <= pass_los]

        tlm_csv = run_dir / f"pass_{chosen_pass_id}_telemetry_delivered_simulated.csv"
        with tlm_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=trace_fields)
            w.writeheader()
            w.writerows(delivered_rows)
        s6_info = {
            "status": "PASSED",
            "pass_id": chosen_pass_id,
            "station": chosen_pass["station"],
            "telemetry_csv": tlm_csv.name,
            "seed": telemetry_seed,
            "pass_start_utc": chosen_pass["start_utc"],
            "pass_end_utc": chosen_pass["end_utc"],
            "rows_recorded": len(trace_rows),
            "rows_delivered": len(delivered_rows),
        }
        stages_by_name[current_stage] = s6_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": tlm_csv.name,
            "detail": f"pass_id={chosen_pass_id}, seed={telemetry_seed}",
        })

        # Stage 7: Detector, dashboard evaluation, and no-key assistant summary
        current_stage = "stage7_detector_dashboard"
        t0 = _utc_now()
        flags = detect_telemetry(
            tlm_csv,
            TLM_DIR / "limits.json",
            TLM_DIR / "thresholds.json",
            mode="extended",
        )
        first_reasons = list(flags[0]["reasons"]) if flags else []
        first_flag_utc = str(flags[0]["timestamp_utc"]) if flags else ""
        domain = classify_domain(first_reasons) if first_reasons else "none"
        dash_info = _evaluate_dashboard_on_telemetry(
            tlm_csv,
            now_utc=pass_los + timedelta(seconds=float(viewed_after_s)),
            flag_count=len(flags),
        )
        # Detector time is data time. The operator only learns of it when the data reaches the ground.
        if flags:
            first_flag_dt = _parse_iso_utc(first_flag_utc)
            awareness_dt = max(first_flag_dt, pass_aos)
            ground_awareness_utc = awareness_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            data_to_awareness_s = (awareness_dt - first_flag_dt).total_seconds()
        else:
            ground_awareness_utc = ""
            data_to_awareness_s = None
        asst_summary = _build_assistant_no_key_summary(
            chosen_pass_id,
            tlm_csv,
            flags,
            domain,
            first_reasons,
            dash_info,
        )

        analysis_json = run_dir / "telemetry_analysis_simulated.json"
        s7_payload = {
            "data_type": "simulated",
            "pass_id": chosen_pass_id,
            "station": chosen_pass["station"],
            "seed": telemetry_seed,
            "detector_ran": True,
            "flag_count": len(flags),
            "first_flag_utc": first_flag_utc,
            "ground_awareness_utc": ground_awareness_utc,
            "data_to_awareness_s": data_to_awareness_s,
            "delivering_pass_start_utc": chosen_pass["start_utc"],
            "delivering_pass_end_utc": chosen_pass["end_utc"],
            "rows_recorded": len(trace_rows),
            "rows_delivered": len(delivered_rows),
            "first_reasons": first_reasons,
            "domain": domain,
            **dash_info,
            "assistant_no_key_summary": asst_summary,
        }
        analysis_json.write_text(json.dumps(s7_payload, indent=2) + "\n", encoding="utf-8")

        s7_info = {"status": "PASSED", **s7_payload}
        stages_by_name[current_stage] = s7_info
        stages_records[stage_idx[current_stage]].update({
            "status": "PASSED",
            "started_utc": t0,
            "finished_utc": _utc_now(),
            "output_file": analysis_json.name,
            "detail": f"flags={len(flags)}, domain={domain}, dashboard={dash_info['dashboard_overall_level']}",
        })

        manifest["outcome"] = "PASSED"
        write_manifest()
        return {
            "run_id": run_id,
            "run_dir": str(run_dir),
            "outcome": "PASSED",
            "failed_stage": None,
            "failure_reason": None,
            "manifest": manifest,
            "stages_by_name": stages_by_name,
        }

    except Exception as exc:  # noqa: BLE001
        reason = f"{type(exc).__name__}: {exc}"
        stages_records[stage_idx[current_stage]].update({
            "status": "FAILED",
            "finished_utc": _utc_now(),
            "detail": reason,
        })
        stages_by_name[current_stage] = {"status": "FAILED", "failure_reason": reason}
        manifest["outcome"] = "FAILED"
        manifest["failed_stage"] = current_stage
        manifest["failure_reason"] = reason
        write_manifest()
        return {
            "run_id": run_id,
            "run_dir": str(run_dir),
            "outcome": "FAILED",
            "failed_stage": current_stage,
            "failure_reason": reason,
            "manifest": manifest,
            "stages_by_name": stages_by_name,
        }


def main() -> None:
    ap = argparse.ArgumentParser(description="Run end-to-end Capstone integration chain.")
    ap.add_argument("--run-id", default="nominal_raan45_s11")
    ap.add_argument("--out-dir", type=Path, default=INT_DIR / "out")
    ap.add_argument("--raan-deg", type=float, default=45.0)
    ap.add_argument("--tle-age-hours", type=float, default=6.0)
    ap.add_argument("--rate-kbps", type=float, default=DEFAULT_RATE_KBPS)
    ap.add_argument("--telemetry-seed", type=int, default=11)
    ap.add_argument("--fault-run", action="store_true", help="allow fault injection for non-11 seeds")
    ap.add_argument("--fault-family", default=None)
    ap.add_argument("--onset-step", type=int, default=None)
    ap.add_argument("--viewed-after-s", type=float, default=0.0, help="seconds after LOS that the operator looks at the dashboard")
    args = ap.parse_args()

    res = run_pipeline(
        run_id=args.run_id,
        out_base=args.out_dir,
        raan_deg=args.raan_deg,
        tle_age_hours=args.tle_age_hours,
        downlink_rate_kbps=args.rate_kbps,
        telemetry_seed=args.telemetry_seed,
        telemetry_normal_only=not args.fault_run,
        telemetry_fault_family=args.fault_family,
        telemetry_onset_step=args.onset_step,
        viewed_after_s=args.viewed_after_s,
    )
    print(json.dumps({
        "run_id": res["run_id"],
        "outcome": res["outcome"],
        "failed_stage": res["failed_stage"],
        "failure_reason": res["failure_reason"],
        "manifest_path": str(Path(res["run_dir"]) / "manifest.json"),
    }, indent=2))
    if res["outcome"] != "PASSED":
        sys.exit(1)


if __name__ == "__main__":
    main()
