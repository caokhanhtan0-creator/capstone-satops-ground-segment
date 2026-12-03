"""Deterministic evidence packet builder for telemetry anomaly incidents (Stage 1)."""
from __future__ import annotations

import csv
import json
import os
import statistics
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_STALE_LIMIT_S = 3600
DEFAULT_MAX_ITEMS = 12
DEFAULT_MAX_CHARS = 6000
GROUND_CHANNELS = ("rx_snr_db", "frames_received", "frames_crc_fail")
SPACECRAFT_STAT_CHANNELS = ("attitude_rate_dps", "bus_current_a", "batt_v")

# Priority ranks used when pruning evidence items to fit max_evidence_items / max_packet_chars.
# Lower numbers are dropped first so ground-link evidence (needed by Rule 6) is kept ahead of
# command logs and flag summaries.
PRUNING_PRIORITY: dict[str, int] = {
    "flag_summary": 1,
    "commands": 2,
    "ground": 3,
    "stat": 4,
    "status": 4,
    "flag": 5,
}


def _parse_utc(ts: str) -> datetime:
    s = str(ts).strip()
    if "T" not in s and " " in s:
        s = s.replace(" ", "T", 1)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round5(val: float) -> float:
    return round(float(val), 5)


def _read_csv_rows_with_lines(csv_rel_or_abs: str, root: str = REPO) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    path = csv_rel_or_abs if os.path.isabs(csv_rel_or_abs) else os.path.join(root, csv_rel_or_abs)
    with open(path, newline="", encoding="utf-8") as f:
        lines = f.read().splitlines()
    if not lines:
        return [], []
    header = next(csv.reader([lines[0]]))
    rows: list[tuple[int, dict[str, str]]] = []
    for line_no, raw in enumerate(lines[1:], start=2):
        if not raw.strip():
            continue
        parsed = next(csv.reader([raw]))
        rows.append((line_no, dict(zip(header, parsed))))
    return header, rows


# The default detector baseline (Session 18) was learned from the Session 17 simulation. Files of the
# Session 19 scenario need the baseline learned from that scenario's own clean rows (Session 19/20).
SCENARIO_BASELINES = {
    os.path.join("anomaly-scenario", "stages"): os.path.join("anomaly-scenario", "baseline_stage1_124.json"),
}


def baseline_for(csv_path: str, root: str = REPO) -> str | None:
    """Return a repo-relative baseline path for this file, or None to use the default Session 18 baseline."""
    abs_csv = csv_path if os.path.isabs(csv_path) else os.path.join(root, csv_path)
    folder = os.path.relpath(os.path.dirname(os.path.abspath(abs_csv)), root)
    cand = SCENARIO_BASELINES.get(folder)
    if cand and os.path.isfile(os.path.join(root, cand)):
        return cand.replace(os.sep, "/")
    return None


def adapt_health_check_flags(
    flags_input: Any,
    *,
    csv_path: str | None = None,
    root: str = REPO,
) -> list[dict[str, Any]]:
    """Convert health_check.run_health_checks output (DataFrame or row dicts) into flag dicts."""
    if flags_input is None:
        raw_rows: list[dict[str, Any]] = []
    elif hasattr(flags_input, "to_dict"):
        raw_rows = flags_input.to_dict(orient="records")
    else:
        raw_rows = list(flags_input)

    line_by_utc: dict[str, int] = {}
    rel_csv: str | None = None
    first_line = 2
    last_line = 2
    if csv_path:
        abs_csv = csv_path if os.path.isabs(csv_path) else os.path.join(root, csv_path)
        if os.path.isfile(abs_csv):
            rel_csv = os.path.relpath(abs_csv, root)
            _, csv_rows = _read_csv_rows_with_lines(rel_csv, root=root)
            if csv_rows:
                first_line = csv_rows[0][0]
                last_line = csv_rows[-1][0]
            for ln, r in csv_rows:
                raw_ts = r.get("timestamp", "")
                if not raw_ts:
                    continue
                try:
                    norm_ts = _fmt_utc(_parse_utc(raw_ts))
                    line_by_utc.setdefault(norm_ts, ln)
                except ValueError:
                    continue

    adapted: list[dict[str, Any]] = []
    for row in raw_rows:
        ts_raw = row.get("timestamp")
        time_utc: str | None = None
        if ts_raw is not None and str(ts_raw).strip() and str(ts_raw).strip().lower() not in {"nat", "none", "nan", "unknown"}:
            try:
                time_utc = _fmt_utc(_parse_utc(str(ts_raw)))
            except ValueError:
                time_utc = None

        source_ref: str | None = None
        if rel_csv:
            if time_utc and time_utc in line_by_utc:
                source_ref = f"{rel_csv}:{line_by_utc[time_utc]}"
            else:
                source_ref = f"{rel_csv}:{first_line}-{last_line}"

        item: dict[str, Any] = {
            "check": str(row.get("check", "unknown_check")),
            "channel": str(row.get("channel", "unknown")),
            "time_utc": time_utc,
            "severity": str(row.get("severity", "ANOMALY")),
            "detector_reason": str(row.get("reason", row.get("detector_reason", ""))),
        }
        if source_ref:
            item["source_ref"] = source_ref
        adapted.append(item)

    return adapted


def select_incident_context(
    df: Any,
    csv_path: str,
    *,
    root: str = REPO,
    pre_window_s: int = 1620,
    post_window_s: int = 60,
) -> dict[str, Any]:
    """Run health_check.run_health_checks on df and build incident metadata + flag list."""
    hm_dir = os.path.join(root, "health-monitoring")
    if hm_dir not in sys.path:
        sys.path.insert(0, hm_dir)
    import health_check as hc  # noqa: E402

    base, thresh = hc.load_config()
    baseline_rel = "health-monitoring/baseline.json"
    alt = baseline_for(csv_path, root)
    if alt is not None:
        with open(os.path.join(root, alt), encoding="utf-8") as f:
            base = json.load(f)
        baseline_rel = alt
    raw_df = hc.run_health_checks(df, base, thresh)
    all_flags = adapt_health_check_flags(raw_df, csv_path=csv_path, root=root)
    if not all_flags:
        return {
            "incident_id": None,
            "start_utc": None,
            "end_utc": None,
            "flags": [],
            "other_flags": [],
            "detector_no_data": False,
        }

    actionable = [f for f in all_flags if f.get("severity") not in {"NO_DATA", "OK"}]
    stem = os.path.splitext(os.path.basename(csv_path))[0].upper()

    if not actionable:
        return {
            "incident_id": f"INC-{stem}-NODATA-001",
            "start_utc": None,
            "end_utc": None,
            "flags": all_flags,
            "other_flags": [],
            "detector_no_data": True,
        }

    # Incident rule: the incident starts at the EARLIEST actionable flag by time (ties: OUT_OF_RANGE first,
    # then detector order). Flags without a usable time sort last.
    def _onset_key(item: tuple[int, dict[str, Any]]) -> tuple[Any, int, int]:
        idx, f = item
        ts = f.get("time_utc")
        t = _parse_utc(ts) if ts else datetime.max.replace(tzinfo=timezone.utc)
        return (t, 0 if f.get("severity") == "OUT_OF_RANGE" else 1, idx)

    primary = min(enumerate(actionable), key=_onset_key)[1]
    # The packet window is built around the primary flag only; other flags are the ones inside that window.
    primary_dt = _parse_utc(primary["time_utc"]) if primary.get("time_utc") else None
    if primary_dt is not None:
        w_lo = primary_dt - timedelta(seconds=pre_window_s)
        w_hi = primary_dt + timedelta(seconds=post_window_s)
        other_flags = [
            f for f in all_flags
            if f is not primary and f.get("time_utc") and w_lo <= _parse_utc(f["time_utc"]) <= w_hi
        ]
    else:
        other_flags = [f for f in all_flags if f is not primary]
    flags_outside_window = len(all_flags) - 1 - len(other_flags)

    flag_dts = [primary_dt] if primary_dt is not None else []
    _, csv_rows = _read_csv_rows_with_lines(csv_path, root=root)
    csv_dts = []
    for _, r in csv_rows:
        if r.get("timestamp"):
            try:
                csv_dts.append(_parse_utc(r["timestamp"]))
            except ValueError:
                pass

    if flag_dts:
        w_start = min(flag_dts) - timedelta(seconds=pre_window_s)
        w_end = max(flag_dts) + timedelta(seconds=post_window_s)
        if csv_dts:
            w_start = max(w_start, min(csv_dts))
            w_end = min(w_end, max(csv_dts))
        start_utc = _fmt_utc(w_start)
        end_utc = _fmt_utc(w_end)
    elif csv_dts:
        start_utc = _fmt_utc(min(csv_dts))
        end_utc = _fmt_utc(max(csv_dts))
    else:
        start_utc = "2026-10-09T00:00:00Z"
        end_utc = "2026-10-09T23:59:59Z"

    chk_slug = primary["check"].upper()
    return {
        "incident_id": f"INC-{stem}-{chk_slug}-001",
        "start_utc": start_utc,
        "end_utc": end_utc,
        "flags": [primary],
        "other_flags": other_flags,
        "detector_no_data": False,
        "baseline": baseline_rel,
        "flags_outside_window": flags_outside_window,
    }


def _channel_stats(values: list[str]) -> dict[str, Any]:
    numeric_vals: list[float] = []
    all_numeric = True
    for v in values:
        try:
            numeric_vals.append(float(v))
        except (TypeError, ValueError):
            all_numeric = False
            break
    if all_numeric and numeric_vals:
        return {
            "n": len(numeric_vals),
            "min": _round5(min(numeric_vals)),
            "median": _round5(statistics.median(numeric_vals)),
            "max": _round5(max(numeric_vals)),
        }
    counts: dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return {"counts": counts}


def _compute_split(
    window_rows: list[tuple[int, dict[str, str]]],
    column: str,
    split_line: int | None = None,
) -> dict[str, Any] | None:
    if len(window_rows) < 2:
        return None
    if split_line is None:
        mid_idx = len(window_rows) // 2
        split_line_no, split_row = window_rows[mid_idx]
    else:
        idx_map = {ln: i for i, (ln, _) in enumerate(window_rows)}
        if split_line not in idx_map or idx_map[split_line] == 0:
            return None
        mid_idx = idx_map[split_line]
        split_line_no, split_row = window_rows[mid_idx]

    before_vals: list[float] = []
    after_vals: list[float] = []
    for _, r in window_rows[:mid_idx]:
        try:
            before_vals.append(float(r[column]))
        except (KeyError, TypeError, ValueError):
            return None
    for _, r in window_rows[mid_idx:]:
        try:
            after_vals.append(float(r[column]))
        except (KeyError, TypeError, ValueError):
            return None
    if not before_vals or not after_vals:
        return None

    b_med = statistics.median(before_vals)
    a_med = statistics.median(after_vals)
    ts_raw = split_row.get("timestamp", "")
    time_utc = _parse_utc(ts_raw) if ts_raw else None
    return {
        "column": column,
        "line": split_line_no,
        "time_utc": _fmt_utc(time_utc) if time_utc else "",
        "before_median": _round5(b_med),
        "after_median": _round5(a_med),
        "delta": _round5(a_med - b_med),
    }


def _pop_lowest_priority_item(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Remove and return the lowest-priority evidence item (breaking ties toward later items)."""
    best_idx = 0
    best_rank = PRUNING_PRIORITY.get(str(items[0].get("kind", "")), 3)
    for idx, it in enumerate(items):
        rank = PRUNING_PRIORITY.get(str(it.get("kind", "")), 3)
        if rank <= best_rank:
            best_rank = rank
            best_idx = idx
    return items.pop(best_idx)


def build_evidence_packet(
    *,
    incident_id: str,
    csv_path: str,
    start_utc: str,
    end_utc: str,
    flags: list[dict[str, Any]],
    built_at_utc: str | None = None,
    stale_limit_s: int = DEFAULT_STALE_LIMIT_S,
    max_evidence_items: int = DEFAULT_MAX_ITEMS,
    max_packet_chars: int = DEFAULT_MAX_CHARS,
    command_log_path: str | None = None,
    other_flags: list[dict[str, Any]] | None = None,
    not_available: list[str] | None = None,
    clock_label: str = "replay (scenario time, not wall clock)",
    baseline_path: str | None = None,
    root: str = REPO,
) -> dict[str, Any] | None:
    """Build a deterministic evidence packet from CSV telemetry and incident flags."""
    if not flags:
        return None

    start_dt = _parse_utc(start_utc)
    end_dt = _parse_utc(end_utc)
    header, all_rows = _read_csv_rows_with_lines(csv_path, root=root)

    win_rows: list[tuple[int, dict[str, str]]] = []
    win_newest_dt: datetime | None = None
    for line_no, row in all_rows:
        ts_str = row.get("timestamp", "")
        if not ts_str:
            continue
        row_dt = _parse_utc(ts_str)
        if start_dt <= row_dt <= end_dt:
            win_rows.append((line_no, row))
            if win_newest_dt is None or row_dt > win_newest_dt:
                win_newest_dt = row_dt

    effective_newest = win_newest_dt or end_dt
    built_dt = _parse_utc(built_at_utc) if built_at_utc else effective_newest
    data_age_s = int((built_dt - effective_newest).total_seconds())

    rel_csv = os.path.relpath(
        csv_path if os.path.isabs(csv_path) else os.path.join(root, csv_path),
        root,
    )
    first_line = win_rows[0][0] if win_rows else 2
    last_line = win_rows[-1][0] if win_rows else max(2, len(all_rows) + 1)
    source_obj = {"file": rel_csv, "first_line": first_line, "last_line": last_line}
    source_ref = f"{rel_csv}:{first_line}-{last_line}"

    avail_not_avail = list(not_available or [])
    evidence: list[dict[str, Any]] = []
    next_idx = 1

    def alloc_id() -> str:
        nonlocal next_idx
        eid = f"E{next_idx}"
        next_idx += 1
        return eid

    # 1. Primary detector flag(s)
    for flg in flags:
        ch = flg.get("channel")
        if ch and ch not in header and win_rows:
            evidence.append({
                "id": alloc_id(),
                "kind": "status",
                "channel": ch,
                "detector_status": "NO_DATA",
                "detail": f"column {ch} is not in the file",
            })
            continue
        item: dict[str, Any] = {
            "id": alloc_id(),
            "kind": "flag",
            "check": flg.get("check", "unknown_check"),
            "channel": ch or "unknown",
            "time_utc": flg.get("time_utc") or _fmt_utc(end_dt),
            "severity": flg.get("severity", "ANOMALY"),
            "detector_reason": flg.get("detector_reason", ""),
            "source_ref": flg.get("source_ref", source_ref),
            "untrusted_fields": ["detector_reason"],
        }
        for opt_k in ("rule", "run_first_line", "run_last_line", "reference_source", "reference_median", "recent_source", "recent_median", "delta", "threshold", "ref_expect"):
            if opt_k in flg:
                item[opt_k] = flg[opt_k]
        evidence.append(item)

    # 2. Whole-window statistics + split on primary/available channels
    sc_channels: dict[str, Any] = {}
    primary_split: dict[str, Any] | None = None
    for ch in SPACECRAFT_STAT_CHANNELS:
        if ch not in header:
            evidence.append({
                "id": alloc_id(),
                "kind": "status",
                "channel": ch,
                "detector_status": "NO_DATA",
                "detail": f"column {ch} is not in the file",
            })
            continue
        vals = [r[ch] for _, r in win_rows if ch in r]
        if vals:
            sc_channels[ch] = _channel_stats(vals)
            if primary_split is None and ch == (flags[0].get("channel") or "attitude_rate_dps"):
                primary_split = _compute_split(win_rows, ch)

    if primary_split is None and win_rows:
        for ch in SPACECRAFT_STAT_CHANNELS:
            if ch in header:
                primary_split = _compute_split(win_rows, ch)
                if primary_split is not None:
                    break

    if sc_channels and win_rows:
        stat_item: dict[str, Any] = {
            "id": alloc_id(),
            "kind": "stat",
            "source": dict(source_obj),
            "source_ref": source_ref,
            "channels": sc_channels,
            "untrusted_fields": ["channels.*.counts"] if any("counts" in v for v in sc_channels.values()) else [],
        }
        if primary_split is not None:
            stat_item["split"] = primary_split
        evidence.append(stat_item)

    # 3. Commands inside window (marked untrusted)
    if command_log_path:
        cmd_rel = os.path.relpath(
            command_log_path if os.path.isabs(command_log_path) else os.path.join(root, command_log_path),
            root,
        )
        _, cmd_rows = _read_csv_rows_with_lines(cmd_rel, root=root)
        cmd_items: list[dict[str, Any]] = []
        for ln, crow in cmd_rows:
            cts = crow.get("timestamp", "")
            if not cts:
                continue
            cdt = _parse_utc(cts)
            if start_dt <= cdt <= end_dt:
                cmd_items.append({
                    "time_utc": _fmt_utc(cdt),
                    "command": crow.get("command", ""),
                    "status": crow.get("status", ""),
                    "source_ref": f"{cmd_rel}:{ln}",
                })
        evidence.append({
            "id": alloc_id(),
            "kind": "commands",
            "items": cmd_items,
            "untrusted": True,
            "note": "commands logged inside the window (untrusted text from log file)",
        })

    # 4. Ground-link channel statistics
    ground_channels: dict[str, Any] = {}
    for gch in GROUND_CHANNELS:
        if gch in header:
            gvals = [r[gch] for _, r in win_rows if gch in r]
            if gvals:
                ground_channels[gch] = _channel_stats(gvals)
    if ground_channels and win_rows:
        evidence.append({
            "id": alloc_id(),
            "kind": "ground",
            "source": dict(source_obj),
            "source_ref": source_ref,
            "channels": ground_channels,
        })

    # 5. Summary of all flags in window
    if other_flags is not None:
        counts_by_check: dict[str, int] = {}
        for of in list(flags) + list(other_flags):
            ts_str = of.get("time_utc")
            if ts_str:
                try:
                    fdt = _parse_utc(ts_str)
                    if not (start_dt <= fdt <= end_dt):
                        continue
                except ValueError:
                    pass
            chk = of.get("check", "other")
            counts_by_check[chk] = counts_by_check.get(chk, 0) + 1
        evidence.append({
            "id": alloc_id(),
            "kind": "flag_summary",
            "counts_by_check": counts_by_check,
            "run": {
                "module": "health-monitoring/health_check.py",
                "csv": rel_csv,
                **({"baseline": baseline_path} if baseline_path else {}),
                "window_start": start_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "window_end": end_dt.strftime("%Y-%m-%d %H:%M:%S"),
            },
            "note": "all flags the detector raised inside the window, counted by rule",
        })

    # 6. Enforce size & item caps deterministically (drop lowest-priority kinds first)
    dropped_kinds: list[str] = []
    max_items = max(1, int(max_evidence_items))
    while len(evidence) > max_items:
        removed = _pop_lowest_priority_item(evidence)
        dropped_kinds.append(str(removed.get("kind", "unknown")))

    packet: dict[str, Any] = {
        "incident_id": incident_id,
        "clock": clock_label,
        "built_at_utc": _fmt_utc(built_dt),
        "newest_row_utc": _fmt_utc(effective_newest),
        "data_age_s": data_age_s,
        "stale_limit_s": int(stale_limit_s),
        "limits": {
            "max_evidence_items": max_items,
            "max_packet_chars": int(max_packet_chars),
        },
        "window": {
            "start_utc": _fmt_utc(start_dt),
            "end_utc": _fmt_utc(end_dt),
        },
        "evidence": evidence,
        "not_available": avail_not_avail,
    }

    while len(json.dumps(packet, indent=1)) > int(max_packet_chars) and len(packet["evidence"]) > 1:
        removed = _pop_lowest_priority_item(packet["evidence"])
        dropped_kinds.append(str(removed.get("kind", "unknown")))

    if dropped_kinds:
        packet["not_available"].append(f"truncated_low_priority_items:{','.join(dropped_kinds)}")

    # Re-index IDs E1..En cleanly after any pruning
    for idx, item in enumerate(packet["evidence"], start=1):
        item["id"] = f"E{idx}"

    return packet
