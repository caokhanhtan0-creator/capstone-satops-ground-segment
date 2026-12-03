#!/usr/bin/env python3
"""Run the Session 36 end-to-end Svalbard station outage demonstration (Scenario E3)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INT_DIR = REPO_ROOT / "capstone" / "integration"
if str(INT_DIR) not in sys.path:
    sys.path.insert(0, str(INT_DIR))

from run_capstone import run_pipeline  # noqa: E402


def main() -> int:
    out_base = Path("/tmp/capstone_demo_e3")
    if out_base.exists():
        shutil.rmtree(out_base)
    out_base.mkdir(parents=True, exist_ok=True)

    # Scenario E3 from capstone/integration/test_run_capstone.py:
    # Svalbard station offline from 11:00:00Z to 13:30:00Z (39600.0 s to 48600.0 s)
    outages = [{"station": "Svalbard", "start_s": 39600.0, "end_s": 48600.0}]
    res = run_pipeline(
        run_id="demo_e3_svalbard_outage",
        out_base=out_base,
        raan_deg=45.0,
        tle_age_hours=6.0,
        outages=outages,
        telemetry_seed=11,
        telemetry_normal_only=True,
    )

    tw = res["stages_by_name"]["stage4_twin"]
    dl = res["stages_by_name"]["stage5_downlink"]
    tlm = res["stages_by_name"]["stage7_detector_dashboard"]
    manifest_path = out_base / "demo_e3_svalbard_outage" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    print("=== E3 SVALBARD STATION OUTAGE SUMMARY (SIMULATED) ===")
    print(f"outcome                : {res['outcome']}")
    print(f"failed_stage           : {res['failed_stage']}")
    print(f"scheduled_passes       : {tw['scheduled_count']}")
    print(f"completed_passes       : {tw['completed_count']}")
    print(f"failed_passes          : {tw['failed_count']}")
    print(f"usable_contact_min     : {tw['usable_contact_minutes']:.2f}")
    print(f"lost_contact_min       : {tw['lost_contact_minutes']:.2f}")
    print(f"total_capacity_mb      : {dl['total_capacity_mb']:.4f}")
    print(f"hk_delivered_mb        : {dl['hk_delivered_mb']:.4f}")
    print(f"hk_backlog_mb          : {dl['hk_backlog_mb']:.4f}")
    print(f"payload_delivered_mb   : {dl['payload_delivered_mb']:.4f}")
    print(f"payload_backlog_mb     : {dl['payload_backlog_mb']:.4f}")
    print(f"payload_dropped_mb     : {dl['payload_dropped_mb']:.4f}")
    print(f"completed_images       : {dl['completed_images']}")
    print(f"detector_flags         : {tlm['flag_count']}")
    print(f"dashboard_overall_level: {tlm['dashboard_overall_level']}")
    print("=== MANIFEST STAGES ===")
    for st in manifest["stages"]:
        print(f"  {st['stage']}: {st['status']} ({st['detail']})")
    return 0 if res["outcome"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
