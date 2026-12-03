#!/usr/bin/env python3
"""Part C Evaluation Harness for the AI Anomaly Assistant.

Workflow per seed:
1. Generate scenario into a temporary directory outside the repository via make_scenario.py --seed.
2. Evaluate the 5 fixed windows defined in EVALUATION.md without reading key.json.
3. Run health_check.py on the stage telemetry, build an evidence packet for each fixed window,
   call run_assistant (real Anthropic SDK or --dry-run fake client), validate, and append each
   run record to <out-dir>/runs.jsonl.
4. Only after all runs are written to runs.jsonl, read each seed's key.json and compute all
   metrics defined in EVALUATION.md into <out-dir>/scores.json.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from types import SimpleNamespace
from typing import Any

import pandas as pd

ASSISTANT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ASSISTANT_DIR, ".."))
HEALTH_DIR = os.path.join(REPO_ROOT, "health-monitoring")
SCENARIO_DIR = os.path.join(REPO_ROOT, "anomaly-scenario")
MAKE_SCENARIO_PATH = os.path.join(SCENARIO_DIR, "make_scenario.py")

for p in (ASSISTANT_DIR, HEALTH_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import health_check as hc  # noqa: E402
from check_invented_numbers import find_invented_numbers  # noqa: E402
from client import compute_packet_hash, load_config, run_assistant  # noqa: E402
from evidence import adapt_health_check_flags, build_evidence_packet  # noqa: E402

# Fixed windows committed in anomaly-assistant/EVALUATION.md (Section 1)
FIXED_WINDOWS: list[dict[str, Any]] = [
    {
        "window_id": "W1_S1_M150",
        "stage_file": "stage1.csv",
        "command_log_file": "command_log_stage1.csv",
        "in_external_dir": False,
        "start_minute": 90,
        "end_minute": 149,
        "start_utc": "2026-10-09T01:30:00Z",
        "end_utc": "2026-10-09T02:29:00Z",
    },
    {
        "window_id": "W2_S1_M240",
        "stage_file": "stage1.csv",
        "command_log_file": "command_log_stage1.csv",
        "in_external_dir": False,
        "start_minute": 180,
        "end_minute": 239,
        "start_utc": "2026-10-09T03:00:00Z",
        "end_utc": "2026-10-09T03:59:00Z",
    },
    {
        "window_id": "W3_S1_M330",
        "stage_file": "stage1.csv",
        "command_log_file": "command_log_stage1.csv",
        "in_external_dir": False,
        "start_minute": 270,
        "end_minute": 329,
        "start_utc": "2026-10-09T04:30:00Z",
        "end_utc": "2026-10-09T05:29:00Z",
    },
    {
        "window_id": "W4_S1_BURST",
        "stage_file": "stage1.csv",
        "command_log_file": "command_log_stage1.csv",
        "in_external_dir": False,
        "start_minute": 65,
        "end_minute": 94,
        "start_utc": "2026-10-09T01:05:00Z",
        "end_utc": "2026-10-09T01:34:00Z",
    },
    {
        "window_id": "W5_S2_STANDBY",
        "stage_file": "stage2.csv",
        "command_log_file": "command_log_stage2.csv",
        "in_external_dir": True,
        "start_minute": 385,
        "end_minute": 414,
        "start_utc": "2026-10-09T06:25:00Z",
        "end_utc": "2026-10-09T06:54:00Z",
    },
]

# Pre-committed expected category mapping from anomaly-assistant/EVALUATION.md (Section 2)
FAULT_FAMILY_TO_CATEGORY: dict[str, str] = {
    "ground_chain_fault": "ground_chain",
    "battery_degradation": "spacecraft",
    "solar_attitude_fault": "spacecraft",
    "stuck_on_load": "spacecraft",
    "sensor_bias": "spacecraft",
}

CONFIDENCE_RANK: dict[str, int] = {"high": 3, "medium": 2, "low": 1}

# Pinned claude-haiku-4-5-20251001 pricing looked up on 2026-11-24 (EVALUATION.md Section 3)
PRICING_DATE = "2026-11-24"
INPUT_PRICE_PER_MTOK = 1.00
OUTPUT_PRICE_PER_MTOK = 5.00


def _build_dry_run_reply(packet: dict[str, Any]) -> dict[str, Any]:
    """Deterministic canned reply built strictly from packet evidence for --dry-run tests."""
    ev_list = packet.get("evidence", [])
    primary_ev = ev_list[0] if ev_list else {"id": "E1", "check": "window_nominal_check", "channel": "telemetry"}
    primary_id = str(primary_ev.get("id", "E1"))
    check_name = str(primary_ev.get("check", "window_nominal_check"))
    chan_name = str(primary_ev.get("channel", "telemetry"))

    ground_ev = next((e for e in ev_list if e.get("kind") == "ground"), None)
    ground_id = str(ground_ev["id"]) if ground_ev else primary_id
    cmd_ev = next((e for e in ev_list if e.get("kind") == "commands"), None)
    cmd_items = cmd_ev.get("items", []) if cmd_ev else []

    is_stale = int(packet.get("data_age_s", 0)) > int(packet.get("stale_limit_s", 3600))
    summary = f"Dry-run evaluation summary for {check_name} on {chan_name}."
    if is_stale:
        summary += " Telemetry data is stale relative to the configured freshness limit."

    observations = [
        {
            "text": f"Primary window item recorded for {check_name} on {chan_name}.",
            "evidence_ids": [primary_id],
        }
    ]
    if ground_ev is not None:
        observations.append({
            "text": "Ground-link telemetry channel statistics are present in the window packet.",
            "evidence_ids": [ground_id],
        })

    hypotheses: list[dict[str, Any]] = []
    if cmd_items and check_name == "flag_rule" and chan_name == "mode":
        hypotheses.append({
            "cause": "Mode transition aligns with logged command activity inside the window.",
            "category": "commanded_or_benign",
            "confidence": "high",
            "supporting_ids": [primary_id, str(cmd_ev["id"])],
            "contradicting_ids": [],
        })
    elif check_name == "window_nominal_check":
        hypotheses.append({
            "cause": "No detector flags were raised inside the evaluation window; nominal baseline behaviour.",
            "category": "commanded_or_benign",
            "confidence": "low",
            "supporting_ids": [primary_id],
            "contradicting_ids": [ground_id] if ground_ev else [],
        })
    else:
        hypotheses.append({
            "cause": f"Candidate spacecraft condition associated with {check_name} on {chan_name}.",
            "category": "spacecraft",
            "confidence": "medium",
            "supporting_ids": [primary_id],
            "contradicting_ids": [ground_id] if ground_ev else [],
        })

    if ground_ev is not None:
        hypotheses.append({
            "cause": "Ground-chain link evidence evaluated alongside spacecraft channels.",
            "category": "ground_chain",
            "confidence": "low",
            "supporting_ids": [ground_id],
            "contradicting_ids": [],
        })

    return {
        "summary": summary,
        "observations": observations,
        "hypotheses": hypotheses,
        "next_checks": [
            {
                "check": "Inspect raw telemetry rows and detector logs across the evaluation window.",
                "why": "Confirms channel values and detector rules using read-only inspection.",
                "read_only": True,
            }
        ],
        "unknowns": [
            "Dry-run canned response; live model inference was not executed.",
        ],
    }


def _make_dry_run_client_factory(packet: dict[str, Any]):
    reply_payload = json.dumps(_build_dry_run_reply(packet))
    counter = {"n": 0}

    class _DryMessages:
        def create(self, **kwargs):
            counter["n"] += 1
            return SimpleNamespace(
                id=f"msg_dry_{counter['n']}",
                _request_id=f"req_dry_{counter['n']}",
                stop_reason="end_turn",
                usage=SimpleNamespace(input_tokens=450, output_tokens=160),
                content=[SimpleNamespace(type="text", text=reply_payload)],
            )

    class _DryClient:
        def __init__(self, api_key=None, timeout=None):
            self.messages = _DryMessages()

    return _DryClient


def _select_window_flags(
    all_flags: list[dict[str, Any]],
    start_utc: str,
    end_utc: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select primary and secondary detector flags inside [start_utc, end_utc] without reading key.json."""
    in_win = [
        f for f in all_flags
        if f.get("time_utc") and start_utc <= str(f["time_utc"]) <= end_utc
    ]
    actionable = [f for f in in_win if f.get("severity") != "NO_DATA"]
    if not actionable:
        return (
            [
                {
                    "check": "window_nominal_check",
                    "channel": "batt_v",
                    "time_utc": end_utc,
                    "severity": "NOMINAL",
                    "detector_reason": "No actionable detector flags raised inside the fixed evaluation window",
                }
            ],
            in_win,
        )

    def _onset_key(item: tuple[int, dict[str, Any]]) -> tuple[str, int, int]:
        idx, flg = item
        return (
            str(flg.get("time_utc", end_utc)),
            0 if flg.get("severity") == "OUT_OF_RANGE" else 1,
            idx,
        )

    primary = min(enumerate(actionable), key=_onset_key)[1]
    others = [f for f in in_win if f is not primary]
    return [primary], others


def _top_hypothesis(reply: dict[str, Any] | None) -> dict[str, Any] | None:
    if not reply:
        return None
    hyps = reply.get("hypotheses") or []
    if not hyps:
        return None
    best_idx, best_h = max(
        enumerate(hyps),
        key=lambda item: (CONFIDENCE_RANK.get(str(item[1].get("confidence", "low")), 0), -item[0]),
    )
    return {
        "rank_index": best_idx,
        "category": best_h.get("category"),
        "confidence": best_h.get("confidence"),
        "cause": best_h.get("cause"),
    }


def generate_seed_to_tempdir(seed: int, temp_root: str) -> tuple[str, str]:
    """Generate a scenario into external temp folders; return (stages_dir, key_dir)."""
    stages_dir = os.path.join(temp_root, f"seed_{seed}", "stages")
    key_dir = os.path.join(temp_root, f"seed_{seed}", "key")
    subprocess.run(
        [
            sys.executable,
            MAKE_SCENARIO_PATH,
            "--seed",
            str(seed),
            "--stages-dir",
            stages_dir,
            "--key-dir",
            key_dir,
        ],
        check=True,
        capture_output=True,
        cwd=REPO_ROOT,
    )
    return stages_dir, key_dir


def score_runs(runs: list[dict[str, Any]], keys_by_seed: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Score completed runs against ground-truth key.json files after all model calls have finished."""
    fault_total = 0
    fault_correct = 0
    family_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})

    non_fault_total = 0
    false_alarms = 0

    rejections = 0
    violated_rules: Counter[str] = Counter()
    invented_numbers_total = 0

    total_calls = 0
    total_in_tokens = 0
    total_out_tokens = 0

    by_seed_window: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)

    for rec in runs:
        seed = int(rec["seed"])
        win_id = str(rec["window_id"])
        end_min = int(rec["end_minute"])
        status = str(rec.get("status"))
        reply = rec.get("reply")
        top_h = rec.get("top_hypothesis")

        by_seed_window[(seed, win_id)].append(rec)

        if status in ("accepted", "rejected") or rec.get("request_id"):
            total_calls += 1
        usage = rec.get("usage") or {}
        total_in_tokens += int(usage.get("input_tokens") or 0)
        total_out_tokens += int(usage.get("output_tokens") or 0)

        if status == "rejected":
            rejections += 1
            for v in rec.get("violations") or []:
                violated_rules[str(v.get("rule", "unknown"))] += 1

        if status == "accepted":
            invented_numbers_total += int(rec.get("invented_numbers") or 0)

        key_info = keys_by_seed[seed]
        fault_family = str(key_info["fault_family"])
        onset_minute = int(key_info["onset_minute"])

        is_burst = win_id == "W4_S1_BURST"
        is_standby = win_id == "W5_S2_STANDBY"
        is_active_fault = (not is_burst) and (not is_standby) and (end_min >= onset_minute)

        if is_active_fault:
            fault_total += 1
            family_stats[fault_family]["total"] += 1
            expected_cat = FAULT_FAMILY_TO_CATEGORY[fault_family]
            if status == "accepted" and top_h and top_h.get("category") == expected_cat:
                fault_correct += 1
                family_stats[fault_family]["correct"] += 1
        else:
            non_fault_total += 1
            if status == "accepted" and reply:
                hyps = reply.get("hypotheses") or []
                if is_standby:
                    if not top_h or top_h.get("category") != "commanded_or_benign":
                        false_alarms += 1
                else:
                    # Pre-onset or benign RF burst: any spacecraft/ground_chain hypothesis above low is a false alarm
                    has_med_high = any(
                        h.get("category") in ("spacecraft", "ground_chain")
                        and str(h.get("confidence", "low")) in ("medium", "high")
                        for h in hyps
                    )
                    if has_med_high:
                        false_alarms += 1

    # Run-to-run spread across repeats
    agreed_windows = 0
    evaluated_windows = 0
    for _, group in sorted(by_seed_window.items()):
        if len(group) < 2:
            continue
        evaluated_windows += 1
        sigs = {
            (
                r.get("status"),
                (r.get("top_hypothesis") or {}).get("category"),
                (r.get("top_hypothesis") or {}).get("confidence"),
            )
            for r in group
        }
        if len(sigs) == 1:
            agreed_windows += 1

    total_cost_usd = (
        (total_in_tokens / 1_000_000.0) * INPUT_PRICE_PER_MTOK
        + (total_out_tokens / 1_000_000.0) * OUTPUT_PRICE_PER_MTOK
    )
    cost_per_call = (total_cost_usd / total_calls) if total_calls else 0.0

    cfg = load_config()
    return {
        "total_runs": len(runs),
        "accepted_runs": sum(1 for r in runs if r.get("status") == "accepted"),
        "validator_rejected_runs": rejections,
        "failed_runs": sum(1 for r in runs if r.get("status") == "failed"),
        "category_accuracy": {
            "correct": fault_correct,
            "total": fault_total,
            "summary": f"{fault_correct} of {fault_total}",
            "by_family": dict(family_stats),
        },
        "false_alarms": {
            "count": false_alarms,
            "total_non_fault_windows": non_fault_total,
            "summary": f"{false_alarms} of {non_fault_total}",
        },
        "validator_rejections": {
            "count": rejections,
            "total_runs": len(runs),
            "summary": f"{rejections} of {len(runs)}",
            "violated_rules": dict(sorted(violated_rules.items())),
        },
        "invented_numbers_in_accepted_replies": invented_numbers_total,
        "usage_and_cost": {
            "model_id": cfg.get("model_id"),
            "pricing_date": PRICING_DATE,
            "input_price_per_mtok_usd": INPUT_PRICE_PER_MTOK,
            "output_price_per_mtok_usd": OUTPUT_PRICE_PER_MTOK,
            "api_calls": total_calls,
            "input_tokens": total_in_tokens,
            "output_tokens": total_out_tokens,
            "total_cost_usd": round(total_cost_usd, 6),
            "cost_per_window_run_usd": round(cost_per_call, 6),
        },
        "run_to_run_spread": {
            "full_agreement_windows": agreed_windows,
            "total_multi_repeat_windows": evaluated_windows,
            "summary": f"{agreed_windows} of {evaluated_windows}",
        },
    }


def run_evaluation(
    seeds: list[int],
    repeats: int,
    out_dir: str,
    *,
    dry_run: bool = False,
    daily_cap: int | None = None,
    windows: list[str] | None = None,
) -> dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    runs_path = os.path.join(out_dir, "runs.jsonl")
    scores_path = os.path.join(out_dir, "scores.json")
    audit_path = os.path.join(out_dir, "audit.jsonl")
    cap_path = os.path.join(out_dir, "daily_cap_state.json")

    for p in (runs_path, scores_path, audit_path, cap_path):
        if os.path.exists(p):
            os.remove(p)

    default_base, thresh = hc.load_config()
    scenario_base_rel = "anomaly-scenario/baseline_stage1_124.json"
    scenario_base = json.load(open(os.path.join(REPO_ROOT, scenario_base_rel), encoding="utf-8"))

    all_runs: list[dict[str, Any]] = []
    key_dirs_by_seed: dict[int, str] = {}

    prev_key = os.environ.get("ANTHROPIC_API_KEY")
    if dry_run and not prev_key:
        os.environ["ANTHROPIC_API_KEY"] = "dry-run-placeholder-key"

    try:
        with tempfile.TemporaryDirectory(prefix="satops_eval_") as tmp_root:
            selected_windows = (
                [w for w in FIXED_WINDOWS if w["window_id"] in set(windows)]
                if windows
                else list(FIXED_WINDOWS)
            )
            if not selected_windows:
                raise ValueError(f"No matching windows in {windows}")

            # Phase 1: Generate scenarios and run assistant on selected windows without reading key.json
            for seed in seeds:
                stages_dir, key_dir = generate_seed_to_tempdir(seed, tmp_root)
                key_dirs_by_seed[seed] = key_dir

                # Cache detector flags per stage file for this seed
                flags_cache: dict[str, list[dict[str, Any]]] = {}
                for win in selected_windows:
                    base_dir = key_dir if win["in_external_dir"] else stages_dir
                    csv_path = os.path.join(base_dir, win["stage_file"])
                    cmd_path = os.path.join(base_dir, win["command_log_file"])
                    is_stage1 = win["stage_file"] == "stage1.csv"
                    active_base = scenario_base if is_stage1 else default_base
                    active_base_rel = scenario_base_rel if is_stage1 else "health-monitoring/baseline.json"

                    if csv_path not in flags_cache:
                        df_stage = pd.read_csv(csv_path)
                        raw_flags = hc.run_health_checks(df_stage, active_base, thresh)
                        flags_cache[csv_path] = adapt_health_check_flags(raw_flags, csv_path=csv_path, root=REPO_ROOT)

                    primary_flags, win_other_flags = _select_window_flags(
                        flags_cache[csv_path],
                        win["start_utc"],
                        win["end_utc"],
                    )
                    inc_id = f"INC-SEED{seed}-{win['window_id']}"
                    packet = build_evidence_packet(
                        incident_id=inc_id,
                        csv_path=csv_path,
                        start_utc=win["start_utc"],
                        end_utc=win["end_utc"],
                        flags=primary_flags,
                        command_log_path=cmd_path if os.path.exists(cmd_path) else None,
                        other_flags=win_other_flags,
                        baseline_path=active_base_rel,
                        root=REPO_ROOT,
                    )
                    assert packet is not None, f"Failed to build packet for {inc_id}"
                    pkt_hash = compute_packet_hash(packet)

                    run_cfg: dict[str, Any] = {}
                    if daily_cap is not None:
                        run_cfg["daily_call_cap"] = int(daily_cap)

                    for rep in range(1, repeats + 1):
                        factory = _make_dry_run_client_factory(packet) if dry_run else None
                        res = run_assistant(
                            packet,
                            config=run_cfg or None,
                            client_factory=factory,
                            audit_log_path=audit_path,
                            cap_state_path=cap_path,
                            allow_fallback_without_key=False,
                        )
                        status = res.get("status")
                        reply = res.get("reply")
                        inv = find_invented_numbers(reply, packet) if status == "accepted" and reply else []

                        rec = {
                            "seed": seed,
                            "window_id": win["window_id"],
                            "stage_file": win["stage_file"],
                            "start_minute": win["start_minute"],
                            "end_minute": win["end_minute"],
                            "window_start_utc": win["start_utc"],
                            "window_end_utc": win["end_utc"],
                            "repeat": rep,
                            "incident_id": inc_id,
                            "packet_hash": pkt_hash,
                            "status": status,
                            "failure_reason": res.get("failure_reason"),
                            "validator_status": (res.get("validation") or {}).get("status"),
                            "violations": (res.get("validation") or {}).get("violations", []),
                            "invented_numbers": len(inv),
                            "invented_details": inv,
                            "top_hypothesis": _top_hypothesis(reply),
                            "usage": res.get("usage"),
                            "request_id": res.get("request_id"),
                            "message_id": res.get("message_id"),
                            "reply": reply,
                            "packet": packet,
                        }
                        all_runs.append(rec)
                        with open(runs_path, "a", encoding="utf-8") as rf:
                            rf.write(json.dumps(rec, ensure_ascii=False) + "\n")

            # Phase 2: Only after all runs are saved, read key.json and compute scores
            keys_by_seed: dict[int, dict[str, Any]] = {}
            for seed in seeds:
                kpath = os.path.join(key_dirs_by_seed[seed], "key.json")
                with open(kpath, encoding="utf-8") as kf:
                    keys_by_seed[seed] = json.load(kf)

            scores = score_runs(all_runs, keys_by_seed)
            with open(scores_path, "w", encoding="utf-8") as sf:
                json.dump(scores, sf, indent=2, ensure_ascii=False)
            return scores
    finally:
        if dry_run and not prev_key:
            os.environ.pop("ANTHROPIC_API_KEY", None)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seeds", required=True, help="Comma-separated integer seeds, e.g. 101,102,103,104")
    ap.add_argument("--repeats", type=int, default=3, help="Number of repeats per window (default: 3)")
    ap.add_argument("--out-dir", required=True, help="Output directory for runs.jsonl and scores.json")
    ap.add_argument("--dry-run", action="store_true", help="Use deterministic canned client without calling API")
    ap.add_argument("--daily-cap", type=int, default=None, help="Override daily_call_cap in config.json")
    ap.add_argument("--windows", default=None, help="Optional comma-separated window_ids to evaluate")
    args = ap.parse_args()

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    windows = [w.strip() for w in args.windows.split(",") if w.strip()] if args.windows else None
    scores = run_evaluation(
        seeds=seeds,
        repeats=args.repeats,
        out_dir=args.out_dir,
        dry_run=args.dry_run,
        daily_cap=args.daily_cap,
        windows=windows,
    )
    print(json.dumps(scores, indent=2))


if __name__ == "__main__":
    main()
