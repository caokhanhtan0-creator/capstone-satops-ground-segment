#!/usr/bin/env python3
"""Check an evidence packet against the files it claims to come from.

A packet is only worth sending to a model if every number in it can be traced. This
script re-opens each source file and recomputes what the packet says, so a wrong
`source_ref`, a hand-typed number or a wrong data_age_s is found before any API call.

Packet conventions it checks (see ASSISTANT_DESIGN.md section 3):
  - top level: incident_id, built_at_utc, newest_row_utc, data_age_s, stale_limit_s,
    limits{max_evidence_items, max_packet_chars}, evidence[], not_available[]
  - data_age_s == built_at_utc - newest_row_utc, in seconds (replay clock: for a replayed
    scenario built_at_utc is the scenario time, never the wall clock)
  - ids are E1..En in order, at most limits.max_evidence_items items, and the JSON text is
    at most limits.max_packet_chars characters
  - item["source"] = {file, first_line, last_line}: lines of a CSV file, 1 = header
  - item["channels"] = {column: {n, min, median, max}}  (numeric)
                       {column: {counts: {value: n}}}   (text)
    recomputed from source and compared (absolute tolerance 6e-5, the packet rounds to 5 places)
  - item["split"]  = {column, line, time_utc, before_median, after_median, delta}: medians of the
    lines before / from `line` on, inside source
  - item["reference_source"] / ["recent_source"] with reference_median / recent_median:
    medians of those line ranges for item["channel"]
  - item["kind"] == "flag_summary" with "run": the detector is re-run on run.csv and the flags
    inside the window are recounted per rule (needs pandas)
  - item["ref_expect"] = [{"ref": "file:line", "text": "..."}]: the text must be on that line

Usage:  python3 anomaly-assistant/check_packet.py packet.json [more.json ...]
Exit code 0 = all packets pass, 1 = at least one problem.
"""
import csv, json, os, statistics, sys
from datetime import datetime

TOL = 6e-5
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _utc(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _read_lines(path):
    with open(path, newline="", encoding="utf-8") as f:
        return f.read().splitlines()


def _rows(path, first, last):
    lines = _read_lines(path)
    if first < 2 or last > len(lines) or first > last:
        raise ValueError(f"lines {first}-{last} outside {os.path.basename(path)} (has {len(lines)} lines)")
    header = next(csv.reader([lines[0]]))
    return [dict(zip(header, r)) for r in csv.reader(lines[first - 1:last])]


def _close(a, b):
    return a is not None and b is not None and abs(float(a) - float(b)) <= TOL


def _check_channels(item, problems, root):
    src = item["source"]
    path = os.path.join(root, src["file"])
    try:
        rows = _rows(path, src["first_line"], src["last_line"])
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{item['id']}: cannot read source {src}: {exc}")
        return
    for col, claim in item.get("channels", {}).items():
        if col not in rows[0]:
            problems.append(f"{item['id']}: column {col!r} not in {src['file']}")
            continue
        vals = [r[col] for r in rows]
        if "counts" in claim:
            real = {}
            for v in vals:
                real[v] = real.get(v, 0) + 1
            if real != claim["counts"]:
                problems.append(f"{item['id']}.{col}: counts {claim['counts']} != file {real}")
            continue
        nums = [float(v) for v in vals]
        real = {"n": len(nums), "min": min(nums), "median": statistics.median(nums), "max": max(nums)}
        for k, v in real.items():
            if k == "n":
                if claim.get("n") != v:
                    problems.append(f"{item['id']}.{col}.n: packet {claim.get('n')} != file {v}")
            elif not _close(claim.get(k), v):
                problems.append(f"{item['id']}.{col}.{k}: packet {claim.get(k)} != file {v:.5f}")
    sp = item.get("split")
    if sp:
        path = os.path.join(root, src["file"])
        col, line = sp["column"], sp["line"]
        before = [float(r[col]) for r in _rows(path, src["first_line"], line - 1)]
        after = [float(r[col]) for r in _rows(path, line, src["last_line"])]
        row = _rows(path, line, line)[0]
        if sp.get("time_utc") and sp["time_utc"] != row["timestamp"].replace(" ", "T") + "Z":
            problems.append(f"{item['id']}.split.time_utc {sp['time_utc']} != timestamp on line {line}: {row['timestamp']}")
        bm, am = statistics.median(before), statistics.median(after)
        for k, v in (("before_median", bm), ("after_median", am), ("delta", am - bm)):
            if not _close(sp.get(k), v):
                problems.append(f"{item['id']}.split.{k}: packet {sp.get(k)} != file {v:.5f}")


def _check_flag(item, problems, root):
    for key, med in (("reference_source", "reference_median"), ("recent_source", "recent_median")):
        if key in item:
            s = item[key]
            vals = [float(r[item["channel"]]) for r in _rows(os.path.join(root, s["file"]), s["first_line"], s["last_line"])]
            if not _close(item.get(med), statistics.median(vals)):
                problems.append(f"{item['id']}.{med}: packet {item.get(med)} != file {statistics.median(vals):.5f}")
    if "reference_median" in item and "recent_median" in item and "delta" in item:
        if not _close(item["delta"], item["recent_median"] - item["reference_median"]):
            problems.append(f"{item['id']}.delta is not recent_median - reference_median")


def _check_flag_summary(item, problems, root):
    """Re-run the real detector on the real file and recount (needs pandas)."""
    run = item["run"]
    try:
        import pandas as pd
        sys.path.insert(0, os.path.join(root, "health-monitoring"))
        import health_check as hc
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{item['id']}: cannot recount flags (pandas/health_check unavailable: {exc!r})")
        return
    base, th = hc.load_config()
    if run.get("baseline"):
        with open(os.path.join(root, run["baseline"]), encoding="utf-8") as bf:
            base = json.load(bf)
    flags = hc.run_health_checks(pd.read_csv(os.path.join(root, run["csv"])), base, th)
    w = flags[(flags.timestamp >= run["window_start"]) & (flags.timestamp <= run["window_end"])]
    real = {k: int(v) for k, v in w["check"].value_counts().items()}
    if real != item["counts_by_check"]:
        problems.append(f"{item['id']}: counts_by_check {item['counts_by_check']} != detector {real}")


def check_packet(packet, root=REPO):
    problems = []
    ev = packet.get("evidence", [])
    ids = [e.get("id") for e in ev]
    if ids != [f"E{i}" for i in range(1, len(ev) + 1)]:
        problems.append(f"ids must be E1..E{len(ev)} in order, got {ids}")
    lim = packet.get("limits", {})
    if lim.get("max_evidence_items") and len(ev) > lim["max_evidence_items"]:
        problems.append(f"{len(ev)} items > max_evidence_items {lim['max_evidence_items']}")
    text = json.dumps(packet, indent=1)
    if lim.get("max_packet_chars") and len(text) > lim["max_packet_chars"]:
        problems.append(f"{len(text)} chars > max_packet_chars {lim['max_packet_chars']}")
    try:
        age = (_utc(packet["built_at_utc"]) - _utc(packet["newest_row_utc"])).total_seconds()
        if packet.get("data_age_s") != int(age):
            problems.append(f"data_age_s {packet.get('data_age_s')} != built_at_utc - newest_row_utc = {int(age)}")
    except (KeyError, ValueError) as exc:
        problems.append(f"cannot check data_age_s: {exc!r}")
    for item in ev:
        try:
            if "source" in item:
                _check_channels(item, problems, root)
            if item.get("kind") == "flag":
                _check_flag(item, problems, root)
            if item.get("kind") == "flag_summary":
                _check_flag_summary(item, problems, root)
            for exp in item.get("ref_expect", []):
                fpath, line = exp["ref"].rsplit(":", 1)
                lines = _read_lines(os.path.join(root, fpath))
                n = int(line)
                if n < 1 or n > len(lines):
                    problems.append(f"{item['id']}: {exp['ref']} is outside the file ({len(lines)} lines)")
                elif exp["text"] not in lines[n - 1]:
                    problems.append(f"{item['id']}: {exp['ref']} does not contain {exp['text']!r}; the line is {lines[n - 1].strip()!r}")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{item.get('id')}: check failed: {exc!r}")
    return problems


def main(argv):
    bad = 0
    for p in argv:
        problems = check_packet(json.load(open(p, encoding="utf-8")))
        print(("FAIL " if problems else "PASS ") + p)
        for line in problems:
            print("   -", line)
        bad += bool(problems)
    return 1 if bad or not argv else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
