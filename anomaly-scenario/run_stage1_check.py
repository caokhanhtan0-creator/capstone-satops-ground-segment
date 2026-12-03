#!/usr/bin/env python3
"""
Refonte Learning - Satellite Operations Specialist
Session 20: Stage 1 Health Check Evaluation Runner

Executes health monitoring checks specifically on stage1.csv using the
dedicated Stage 1 relearned baseline (anomaly-scenario/baseline_stage1_124.json)
and thresholds.json, without modifying the Session 18 default configuration.
"""

import argparse
import json
import sys
from pathlib import Path
import pandas as pd

# Setup path to import health_check module
REPO_ROOT = Path(__file__).resolve().parent.parent
HEALTH_MONITORING_DIR = REPO_ROOT / "health-monitoring"
sys.path.insert(0, str(HEALTH_MONITORING_DIR))

try:
    import health_check  # noqa: E402
except ImportError as e:
    sys.exit(f"Error importing health_check module: {e}")

DEFAULT_STAGE1 = REPO_ROOT / "anomaly-scenario" / "stages" / "stage1.csv"
DEFAULT_BASELINE = REPO_ROOT / "anomaly-scenario" / "baseline_stage1_124.json"
DEFAULT_THRESHOLDS = HEALTH_MONITORING_DIR / "thresholds.json"


def main():
    parser = argparse.ArgumentParser(
        description="Run Stage 1 health check evaluation with specified telemetry and baseline."
    )
    parser.add_argument(
        "--telemetry",
        type=Path,
        default=DEFAULT_STAGE1,
        help="Path to telemetry CSV file (default: stages/stage1.csv)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE,
        help="Path to baseline JSON file (default: baseline_stage1_124.json)",
    )
    parser.add_argument(
        "--thresholds",
        type=Path,
        default=DEFAULT_THRESHOLDS,
        help="Path to thresholds JSON file (default: health-monitoring/thresholds.json)",
    )
    args = parser.parse_args()

    if not args.telemetry.exists():
        sys.exit(f"Telemetry file not found: {args.telemetry}")
    if not args.baseline.exists():
        sys.exit(f"Baseline file not found: {args.baseline}")
    if not args.thresholds.exists():
        sys.exit(f"Thresholds file not found: {args.thresholds}")

    # Load data structures required by run_health_checks(df, base, thresh)
    df = pd.read_csv(args.telemetry)
    with open(args.baseline, "r", encoding="utf-8") as f:
        base = json.load(f)
    with open(args.thresholds, "r", encoding="utf-8") as f:
        thresh = json.load(f)

    # Execute health checks
    flags = health_check.run_health_checks(df, base, thresh)

    # Print output table
    if flags is not None and not flags.empty:
        print(flags.to_string())
    else:
        print("No flags detected.")


if __name__ == "__main__":
    main()