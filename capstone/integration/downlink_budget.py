#!/usr/bin/env python3
"""Stage 5: Priority downlink queue and budget calculator (housekeeping first, resumable payload chunks)."""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Placeholder design constants from CAPSTONE_SCOPE.md Section 3 & GROUND_STATION_STRATEGY.md Part B
DEFAULT_RATE_KBPS = 38.4          # placeholder: 38,400 bit/s
DEFAULT_EFFICIENCY = 0.80         # placeholder: 80% framing/protocol efficiency
DEFAULT_HK_GENERATED_MB = 0.50    # placeholder: 0.50 MB/day housekeeping telemetry
DEFAULT_NUM_IMAGES = 6            # placeholder: 6 images/day
DEFAULT_IMAGE_SIZE_MB = 8.0       # placeholder: 8.0 MB per image (48.00 MB/day)
DEFAULT_CHUNK_SIZE_MB = 0.25      # placeholder: 0.25 MB resumable payload chunks
DEFAULT_BUFFER_CAP_MB = 128.0     # placeholder: 128.0 MB onboard payload buffer capacity
DEFAULT_EPOCH_UTC = "2026-11-27T00:00:00Z"


def pass_capacity_mb(duration_s: float, rate_kbps: float = DEFAULT_RATE_KBPS, efficiency: float = DEFAULT_EFFICIENCY) -> float:
    """Decimal MB (1 MB = 10^6 bytes) deliverable in duration_s seconds."""
    if duration_s <= 0.0:
        return 0.0
    bytes_transferred = (rate_kbps * 1000.0) * float(duration_s) * efficiency / 8.0
    return bytes_transferred / 1_000_000.0


def simulate_downlink_queue(
    passes: list[dict[str, Any]],
    *,
    rate_kbps: float = DEFAULT_RATE_KBPS,
    efficiency: float = DEFAULT_EFFICIENCY,
    hk_generated_mb: float = DEFAULT_HK_GENERATED_MB,
    num_images: int = DEFAULT_NUM_IMAGES,
    image_size_mb: float = DEFAULT_IMAGE_SIZE_MB,
    chunk_size_mb: float = DEFAULT_CHUNK_SIZE_MB,
    buffer_capacity_mb: float = DEFAULT_BUFFER_CAP_MB,
    epoch_utc: str = DEFAULT_EPOCH_UTC,
) -> dict[str, Any]:
    epoch_dt = datetime.fromisoformat(epoch_utc.replace("Z", "+00:00")).astimezone(timezone.utc)

    # Housekeeping is generated and queued at the start of the 24h cycle (priority 1, REQ-O2)
    hk_queue_mb = float(hk_generated_mb)
    hk_delivered_mb = 0.0

    # Generate num_images evenly across the 24-hour day (every 24h / num_images starting at t=0s)
    interval_s = 86400.0 / max(1, num_images)
    scheduled_images = [
        {"image_id": f"IMG-{i + 1:02d}", "created_s": i * interval_s, "remaining_mb": float(image_size_mb)}
        for i in range(num_images)
    ]
    next_img_idx = 0
    payload_queue: list[dict[str, Any]] = []
    payload_delivered_mb = 0.0
    payload_dropped_mb = 0.0
    dropped_images: list[str] = []
    completed_images = 0

    def enqueue_arrivals_up_to(t_s: float) -> None:
        nonlocal next_img_idx, payload_dropped_mb
        while next_img_idx < len(scheduled_images) and scheduled_images[next_img_idx]["created_s"] <= t_s + 1e-9:
            img = dict(scheduled_images[next_img_idx])
            next_img_idx += 1
            payload_queue.append(img)
            # Enforce onboard buffer capacity: drop oldest payload image first, never housekeeping
            while sum(x["remaining_mb"] for x in payload_queue) > buffer_capacity_mb + 1e-9 and len(payload_queue) > 1:
                evicted = payload_queue.pop(0)
                payload_dropped_mb += evicted["remaining_mb"]
                dropped_images.append(evicted["image_id"])

    pass_breakdown: list[dict[str, Any]] = []
    for p in passes:
        usable_s = float(p.get("usable_time_s", 0.0))
        if "end_utc" in p and p["end_utc"]:
            p_end_s = (
                datetime.fromisoformat(str(p["end_utc"]).replace("Z", "+00:00")).astimezone(timezone.utc) - epoch_dt
            ).total_seconds()
        else:
            p_end_s = 0.0
        enqueue_arrivals_up_to(max(0.0, p_end_s))

        cap_mb = pass_capacity_mb(usable_s, rate_kbps=rate_kbps, efficiency=efficiency)
        rem_cap = cap_mb

        # 1. Priority 1: Housekeeping telemetry first (REQ-O2)
        hk_sent = min(hk_queue_mb, rem_cap)
        hk_queue_mb = max(0.0, hk_queue_mb - hk_sent)
        hk_delivered_mb += hk_sent
        rem_cap = max(0.0, rem_cap - hk_sent)

        # 2. Priority 2: Payload chunks (resumable across passes)
        pay_sent = 0.0
        while rem_cap > 1e-12 and payload_queue:
            head = payload_queue[0]
            # Quantize to chunk_size_mb if partial chunk or send exact remaining capacity
            send_now = min(head["remaining_mb"], rem_cap)
            head["remaining_mb"] = max(0.0, head["remaining_mb"] - send_now)
            pay_sent += send_now
            rem_cap = max(0.0, rem_cap - send_now)
            if head["remaining_mb"] <= 1e-12:
                completed_images += 1
                payload_queue.pop(0)

        payload_delivered_mb += pay_sent
        pass_breakdown.append({
            "pass_id": p.get("pass_id", ""),
            "station": p.get("station", ""),
            "state": p.get("state", "COMPLETED"),
            "usable_time_s": round(usable_s, 2),
            "capacity_mb": round(cap_mb, 6),
            "hk_delivered_mb": round(hk_sent, 6),
            "payload_delivered_mb": round(pay_sent, 6),
            "total_delivered_mb": round(hk_sent + pay_sent, 6),
        })

    # Enqueue any remaining images generated before end of 24h day (86400 s)
    enqueue_arrivals_up_to(86400.0)

    payload_generated_mb = float(num_images) * float(image_size_mb)
    payload_backlog_mb = sum(x["remaining_mb"] for x in payload_queue)
    partial_progress_mb = (
        round(image_size_mb - payload_queue[0]["remaining_mb"], 4)
        if payload_queue and payload_queue[0]["remaining_mb"] < image_size_mb - 1e-9
        else 0.0
    )

    return {
        "data_type": "simulated",
        "placeholder_params": {
            "rate_kbps": float(rate_kbps),
            "efficiency": float(efficiency),
            "hk_generated_mb": float(hk_generated_mb),
            "payload_generated_mb": round(payload_generated_mb, 4),
            "image_size_mb": float(image_size_mb),
            "chunk_size_mb": float(chunk_size_mb),
            "buffer_capacity_mb": float(buffer_capacity_mb),
        },
        "total_usable_contact_min": round(sum(float(p.get("usable_time_s", 0.0)) for p in passes) / 60.0, 2),
        "total_capacity_mb": round(sum(x["capacity_mb"] for x in pass_breakdown), 4),
        "total_delivered_mb": round(hk_delivered_mb + payload_delivered_mb, 4),
        "hk_generated_mb": round(float(hk_generated_mb), 4),
        "hk_delivered_mb": round(hk_delivered_mb, 4),
        "hk_backlog_mb": round(hk_queue_mb, 4),
        "payload_generated_mb": round(payload_generated_mb, 4),
        "payload_delivered_mb": round(payload_delivered_mb, 4),
        "payload_backlog_mb": round(payload_backlog_mb, 4),
        "payload_dropped_mb": round(payload_dropped_mb, 4),
        "dropped_images": dropped_images,
        "completed_images": completed_images,
        "partial_image_progress_mb": partial_progress_mb,
        "pass_breakdown": pass_breakdown,
    }


def run_downlink_budget_from_csv(
    passes_csv: Path,
    out_json: Path,
    *,
    rate_kbps: float = DEFAULT_RATE_KBPS,
    efficiency: float = DEFAULT_EFFICIENCY,
    hk_generated_mb: float = DEFAULT_HK_GENERATED_MB,
    num_images: int = DEFAULT_NUM_IMAGES,
    image_size_mb: float = DEFAULT_IMAGE_SIZE_MB,
    buffer_capacity_mb: float = DEFAULT_BUFFER_CAP_MB,
) -> dict[str, Any]:
    if not passes_csv.is_file():
        raise FileNotFoundError(f"Missing twin passes CSV: {passes_csv}")

    with passes_csv.open("r", encoding="utf-8") as f:
        passes = list(csv.DictReader(f))

    result = simulate_downlink_queue(
        passes,
        rate_kbps=rate_kbps,
        efficiency=efficiency,
        hk_generated_mb=hk_generated_mb,
        num_images=num_images,
        image_size_mb=image_size_mb,
        buffer_capacity_mb=buffer_capacity_mb,
    )
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Compute priority downlink delivery and backlog from served passes.")
    ap.add_argument("--passes-csv", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--rate-kbps", type=float, default=DEFAULT_RATE_KBPS)
    ap.add_argument("--efficiency", type=float, default=DEFAULT_EFFICIENCY)
    args = ap.parse_args()

    res = run_downlink_budget_from_csv(
        args.passes_csv,
        args.out_json,
        rate_kbps=args.rate_kbps,
        efficiency=args.efficiency,
    )
    print(json.dumps({k: v for k, v in res.items() if k != "pass_breakdown"}, indent=2))


if __name__ == "__main__":
    main()
