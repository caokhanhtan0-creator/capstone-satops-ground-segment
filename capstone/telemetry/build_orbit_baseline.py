#!/usr/bin/env python3
"""Build the per-orbit-phase bus_temp_c baseline from NORMAL-ONLY simulated runs.

Why this exists: bus_temp_c swings by about +/-5 degC every orbit (max slope ~0.33 degC/min), so a
"6 steps all rising, total >= 1.6 degC" rule fires on every normal warm-up. A drift rule has to ask
"is the value higher than it should be at THIS orbit phase", not "is the value rising".

The baseline uses ONLY normal-only runs with seeds that are not used anywhere else
(BASELINE_SEEDS below, not 11 which is the false-alarm fixture, not dev, not hold-out).
Phase = minutes since the fixed epoch (2026-11-27T00:00:00Z) modulo `orbit_steps` (95 x 60 s).
A real mission would take the phase from orbit propagation; here the generator is anchored to the epoch.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from capstone.telemetry.generate_simulated_telemetry import generate_run  # noqa: E402

BASELINE_SEEDS = [21, 22, 23, 24, 25, 26, 27, 28]
ORBIT_STEPS = 95
EPOCH_UTC = "2026-11-27T00:00:00Z"
OUT = Path(__file__).resolve().parent / "orbit_baseline.json"


def main() -> None:
    by_phase: dict[int, list[float]] = {p: [] for p in range(ORBIT_STEPS)}
    for seed in BASELINE_SEEDS:
        rows, key = generate_run(seed, normal_only=True)
        assert key["fault_family"] == "none"
        for i, r in enumerate(rows):
            by_phase[i % ORBIT_STEPS].append(float(r["bus_temp_c"]))
    means = [round(statistics.mean(by_phase[p]), 4) for p in range(ORBIT_STEPS)]
    residual_sd = statistics.pstdev(
        [v - means[p] for p in range(ORBIT_STEPS) for v in by_phase[p]]
    )
    out = {
        "provenance": "simulated_normal_only_runs",
        "channel": "bus_temp_c",
        "epoch_utc": EPOCH_UTC,
        "step_s": 60,
        "orbit_steps": ORBIT_STEPS,
        "baseline_seeds": BASELINE_SEEDS,
        "min_samples_per_phase": min(len(v) for v in by_phase.values()),
        "residual_sd_degc": round(residual_sd, 4),
        "mean_by_phase": means,
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} residual_sd={out['residual_sd_degc']} min_samples={out['min_samples_per_phase']}")


if __name__ == "__main__":
    main()
