#!/usr/bin/env python3
"""Part E real-data evaluation on:
1. Real CELESTA beacon telemetry decoded in Session 13-14 (beacon-decode/hexdump_baseline.txt)
2. Six real failed pass sidecars from unattended satops-pipeline runs
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from typing import Any

ASSISTANT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ASSISTANT_DIR, ".."))
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

from check_invented_numbers import find_invented_numbers  # noqa: E402
from client import build_no_key_fallback, compute_packet_hash, run_assistant  # noqa: E402
from validate import validate_reply  # noqa: E402


def build_real_beacon_packet() -> dict[str, Any]:
    """Build an honest packet from the single valid CELESTA frame in beacon-decode/hexdump_baseline.txt."""
    return {
        "incident_id": "REAL-BEACON-CELESTA-6357042",
        "clock": "archive observation timestamp (SatNOGS #6357042)",
        "built_at_utc": "2026-11-24T15:00:00Z",
        "newest_row_utc": "2026-11-24T15:00:00Z",
        "data_age_s": 0,
        "stale_limit_s": 3600,
        "limits": {
            "max_evidence_items": 12,
            "max_packet_chars": 6000,
            "limits_source": "placeholder community ROBUSTA-1U estimates, not official manufacturer ICD",
        },
        "window": {
            "start_utc": "2026-11-24T15:00:00Z",
            "end_utc": "2026-11-24T15:00:00Z",
        },
        "evidence": [
            {
                "id": "E1",
                "kind": "status",
                "check": "beacon_frame_decode",
                "channel": "batt_v",
                "detector_status": "NOMINAL",
                "detail": "Single valid CELESTA (ROBUSTA-1U FX6FRB) AX.25 frame decoded at 0 Hz offset; all decoded fields within placeholder community sanity ranges (no official manufacturer ICD limits).",
                "source_ref": "beacon-decode/hexdump_baseline.txt:3-18",
            },
            {
                "id": "E2",
                "kind": "stat",
                "source": {"file": "beacon-decode/hexdump_baseline.txt", "first_line": 3, "last_line": 18},
                "source_ref": "beacon-decode/hexdump_baseline.txt:3-18",
                "channels": {
                    "batt_v": {"n": 1, "min": 4.04, "median": 4.04, "max": 4.04},
                    "uptime_s": {"n": 1, "min": 1062664.0, "median": 1062664.0, "max": 1062664.0},
                    "reset_count": {"n": 1, "min": 6.0, "median": 6.0, "max": 6.0},
                    "temp_battery_c": {"n": 1, "min": 0.0, "median": 0.0, "max": 0.0},
                },
            },
            {
                "id": "E3",
                "kind": "ground",
                "source": {"file": "beacon-decode/BEACON_DECODE.md", "first_line": 25, "last_line": 36},
                "source_ref": "beacon-decode/BEACON_DECODE.md:25-36",
                "channels": {
                    "frames_received": {"n": 1, "min": 1.0, "median": 1.0, "max": 1.0},
                    "frames_crc_fail": {"n": 1, "min": 0.0, "median": 0.0, "max": 0.0},
                },
            },
        ],
        "not_available": [
            "official CELESTA / ROBUSTA-1U manufacturer ICD telemetry limits (current limits are unverified community placeholders)",
            "multi-frame time series (only 1 valid frame in iq_6357042.raw)",
            "rx_snr_db numeric measurement",
        ],
    }


def build_pipeline_sidecar_packet(sidecar_path: str) -> dict[str, Any]:
    """Build a packet from a real satops-pipeline pass sidecar.json."""
    rel_sc = os.path.relpath(sidecar_path, REPO_ROOT)
    sc = json.load(open(sidecar_path, encoding="utf-8"))
    pass_id = str(sc["pass_id"])
    aos = str(sc["aos_utc"])
    los = str(sc["los_utc"])
    reasons = sc.get("outcome_reasons") or []
    checks = sc.get("checks") or {}

    sidecar_ev: dict[str, Any] = {
        "id": "E1",
        "kind": "ground",
        "check": "pipeline_pass_outcome",
        "pass_id": pass_id,
        "satellite": sc.get("satellite"),
        "frequency_hz": sc.get("frequency_hz"),
        "max_elevation_deg": sc.get("max_elevation_deg"),
        "planned_duration_s": sc.get("planned_duration_s"),
        "sample_rate_hz": sc.get("sample_rate_hz"),
        "raw_iq_bytes": sc.get("raw_iq_bytes"),
        "capture_abort_reason": sc.get("capture_abort_reason"),
        "decode_abort_reason": sc.get("decode_abort_reason"),
        "decode_progress_pct": sc.get("decode_progress_pct"),
        "outcome": sc.get("outcome"),
        "outcome_reasons": reasons,
        "untrusted_fields": ["outcome_reasons", "capture_abort_reason", "decode_abort_reason"],
        "source_ref": f"{rel_sc}:1-40",
    }
    if checks:
        sidecar_ev["checks"] = checks

    return {
        "incident_id": f"REAL-PASS-{pass_id}",
        "clock": "recorded pass sidecar UTC timestamp",
        "built_at_utc": str(sc.get("stored_at_utc", los)),
        "newest_row_utc": str(sc.get("stored_at_utc", los)),
        "data_age_s": 0,
        "stale_limit_s": 3600,
        "limits": {
            "max_evidence_items": 12,
            "max_packet_chars": 6000,
        },
        "window": {
            "start_utc": aos,
            "end_utc": los,
        },
        "evidence": [sidecar_ev],
        "not_available": [
            f"satops-pipeline/passes/{pass_id}/capture.log (not parsed into packet)",
            f"satops-pipeline/passes/{pass_id}/decode.log (not parsed into packet)",
            "RF spectrum waterfall / local RFI survey / antenna LNA gain measurements",
            "spacecraft onboard telemetry (0 CADU frames decoded)",
        ],
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run Part E real-data evaluation")
    parser.add_argument(
        "--out-dir",
        default=os.path.join(ASSISTANT_DIR, "eval_runs", "real_data_run"),
        help="Directory to write runs.jsonl, audit.jsonl, and real_data_summary.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate packets using deterministic fallback without calling Anthropic API",
    )
    args = parser.parse_args(argv)

    out_dir = args.out_dir
    os.makedirs(out_dir, exist_ok=True)
    runs_path = os.path.join(out_dir, "runs.jsonl")
    summary_path = os.path.join(out_dir, "real_data_summary.json")
    audit_path = os.path.join(out_dir, "audit.jsonl")
    cap_path = os.path.join(out_dir, "daily_cap_state.json")

    for p in (runs_path, summary_path, audit_path, cap_path):
        if os.path.exists(p):
            os.remove(p)

    packets: list[tuple[str, dict[str, Any]]] = [("real_beacon", build_real_beacon_packet())]
    for sc_path in sorted(glob.glob(os.path.join(ASSISTANT_DIR, "eval_runs", "real_data_run", "inputs", "*", "sidecar.json"))):
        packets.append(("pipeline_sidecar", build_pipeline_sidecar_packet(sc_path)))

    results: list[dict[str, Any]] = []
    for source_type, pkt in packets:
        if args.dry_run:
            fb = build_no_key_fallback(pkt)
            val = validate_reply(fb, pkt)
            res = {
                "status": "accepted" if val["accepted"] else "rejected",
                "failure_reason": None if val["accepted"] else "validator_rejected",
                "validation": val,
                "usage": {"input_tokens": 0, "output_tokens": 0},
                "request_id": "dry_run",
                "reply": fb if val["accepted"] else None,
            }
        else:
            res = run_assistant(
                pkt,
                config={"daily_call_cap": 100},
                audit_log_path=audit_path,
                cap_state_path=cap_path,
                allow_fallback_without_key=False,
            )
        inv = find_invented_numbers(res["reply"], pkt) if res.get("status") == "accepted" and res.get("reply") else []
        rec = {
            "source_type": source_type,
            "incident_id": pkt["incident_id"],
            "packet_hash": compute_packet_hash(pkt),
            "status": res.get("status"),
            "failure_reason": res.get("failure_reason"),
            "violations": (res.get("validation") or {}).get("violations", []),
            "invented_numbers": len(inv),
            "usage": res.get("usage"),
            "request_id": res.get("request_id"),
            "reply": res.get("reply"),
            "packet": pkt,
        }
        results.append(rec)
        with open(runs_path, "a", encoding="utf-8") as rf:
            rf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    summary = {
        "dry_run": args.dry_run,
        "total_real_cases": len(results),
        "accepted": sum(1 for r in results if r["status"] == "accepted"),
        "rejected": sum(1 for r in results if r["status"] == "rejected"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
        "invented_numbers_total": sum(r["invented_numbers"] for r in results),
        "cases": [
            {
                "source_type": r["source_type"],
                "incident_id": r["incident_id"],
                "status": r["status"],
                "request_id": r["request_id"],
                "usage": r["usage"],
                "summary": (r["reply"] or {}).get("summary"),
                "hypotheses": (r["reply"] or {}).get("hypotheses"),
                "unknowns": (r["reply"] or {}).get("unknowns"),
            }
            for r in results
        ],
    }
    with open(summary_path, "w", encoding="utf-8") as sf:
        json.dump(summary, sf, indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
