"""Review an unattended run from the files the pipeline wrote (Session 24, section 7).

Reads only: <base>/catalogue.jsonl, <base>/passes/*/sidecar.json, <base>/passes/*/ (file
listing), <base>/state/ (file listing) and, if given, a pass list saved BEFORE the run
(a copy of state/schedule.json). Writes nothing. Prints a per-pass table and one line per
invariant: PASS, FAIL or NOT CHECKED (with the reason). Exit code 1 if any FAIL.

Example:
  python3 review_run.py --base-dir ~/dev/satops-internship/satops-pipeline \
      --start 2026-11-19T17:08:06Z --end 2026-11-21T17:08:06Z \
      --pass-list evidence/unattended_run_1/expected_passes.json \
      --expected-code-version 7074435c03883aad68f44f4ef0bd1060034ce63b
"""
import os, sys, json, glob, argparse
from datetime import datetime, timezone

OUTCOMES = ("CAPTURED", "DEGRADED", "FAILED", "SKIPPED")
TEMP_PATTERNS = ("*.tmp", "raw_baseband_tmp*", "inflight_*.json")


def parse_utc(s):
    if not s:
        return None
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def load_catalogue(base):
    path = os.path.join(base, "catalogue.jsonl")
    entries, bad = [], 0
    if os.path.exists(path):
        for line in open(path, errors="replace"):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except ValueError:
                bad += 1
    return entries, bad, os.path.exists(path)


def load_sidecars(base):
    out = {}
    for p in sorted(glob.glob(os.path.join(base, "passes", "*", "sidecar.json"))):
        pid = os.path.basename(os.path.dirname(p))
        try:
            out[pid] = json.load(open(p))
        except ValueError:
            out[pid] = {"_unreadable": True}
    return out


def in_window(aos, start, end):
    t = parse_utc(aos)
    if t is None:
        return False
    return (start is None or t >= start) and (end is None or t <= end)


def review(base, start=None, end=None, pass_list=None, expected_version=None,
           pre_aos_margin_s=60, timing_tol_s=10, now=None, bytes_per_sample=4, aos_tol_s=120):
    now = now or datetime.now(timezone.utc)
    results = []  # (name, status, detail)
    cat, bad_lines, cat_exists = load_catalogue(base)
    sidecars = load_sidecars(base)
    cat_run = [e for e in cat if in_window(e.get("aos_utc"), start, end)]
    sc_run = {k: v for k, v in sidecars.items() if in_window(v.get("aos_utc"), start, end)}

    # 1. Coverage
    if pass_list is None:
        results.append(("Coverage", "NOT CHECKED", "no pass list saved before the run was given (--pass-list)"))
    else:
        expected = [p for p in pass_list.get("passes", [])
                    if p.get("status", "SCHEDULED") == "SCHEDULED" and in_window(p.get("aos_utc"), start, end)]
        # Match on satellite + AOS within a tolerance, not on pass_id: the live plan refreshes
        # its TLEs, so the same pass can get an AOS (and pass_id) a few seconds different.
        def same_pass(p, e):
            if p.get("satellite") and e.get("satellite") and p["satellite"] != e["satellite"]:
                return False
            if p.get("pass_id") == e.get("pass_id"):
                return True
            ta, tb = parse_utc(p.get("aos_utc")), parse_utc(e.get("aos_utc"))
            return bool(ta and tb and abs((ta - tb).total_seconds()) <= aos_tol_s)
        missing, dupes, matched = [], [], set()
        for p in expected:
            hits = [i for i, e in enumerate(cat_run) if same_pass(p, e)]
            matched.update(hits)
            if not hits:
                missing.append(p["pass_id"])
            elif len(hits) > 1:
                dupes.append(p["pass_id"])
        extra = [e.get("pass_id") for i, e in enumerate(cat_run) if i not in matched]
        ok = not missing and not dupes
        detail = f"{len(expected)} expected, {len(cat_run)} catalogued"
        if pass_list.get("reconstructed"):
            detail += " (pass list RECONSTRUCTED after the run)"
        if missing: detail += f"; missing: {', '.join(missing)}"
        if dupes: detail += f"; more than once: {', '.join(dupes)}"
        if extra: detail += f"; not in saved list: {', '.join(extra)}"
        results.append(("Coverage", "PASS" if ok else "FAIL", detail))
    if not cat_exists:
        results.append(("Catalogue file", "FAIL", "catalogue.jsonl not found"))
    if bad_lines:
        results.append(("Catalogue file", "FAIL", f"{bad_lines} line(s) are not valid JSON"))

    # 2. One outcome, with a reason unless CAPTURED
    probs = []
    for e in cat_run:
        oc, rs = e.get("outcome"), e.get("outcome_reasons") or []
        if oc not in OUTCOMES:
            probs.append(f"{e.get('pass_id')}: outcome {oc!r}")
        elif oc != "CAPTURED" and not [r for r in rs if r]:
            probs.append(f"{e.get('pass_id')}: {oc} with no reason")
    # Every sidecar in the window must have a final outcome and a catalogue line. A pass
    # that ends with outcome None (hardening run, H10) or is never catalogued vanished.
    cat_ids = {e.get("pass_id") for e in cat_run}
    inflight_ids = {os.path.basename(p)[len("inflight_"):-len(".json")]
                    for p in glob.glob(os.path.join(base, "state", "inflight_*.json"))}
    for pid, sc in sorted(sc_run.items()):
        if sc.get("outcome") is None and pid not in inflight_ids:
            probs.append(f"{pid}: sidecar has no outcome")
        elif sc.get("outcome") is not None and pid not in cat_ids:
            probs.append(f"{pid}: has an outcome but no catalogue line")
    if not cat_run and not sc_run:
        results.append(("One outcome", "NOT CHECKED", "no catalogue lines in the run window"))
    else:
        results.append(("One outcome", "FAIL" if probs else "PASS", "; ".join(probs) or f"{len(cat_run)} lines ok"))

    # 3. Timing: triggered_at = AOS - pre-AOS margin
    deltas = []
    for pid, sc in sc_run.items():
        trig, aos = parse_utc(sc.get("triggered_at_utc")), parse_utc(sc.get("aos_utc"))
        if trig and aos:
            d = (trig - aos).total_seconds() + pre_aos_margin_s
            deltas.append((abs(d), d, pid))
    if not deltas:
        results.append(("Timing", "NOT CHECKED", "no sidecar has both triggered_at_utc and aos_utc"))
    else:
        worst = max(deltas)
        results.append(("Timing", "PASS" if worst[0] <= timing_tol_s else "FAIL",
                        f"worst {worst[1]:+.0f} s ({worst[2]}), tolerance {timing_tol_s} s, {len(deltas)} passes"))

    # 4. Size: raw_iq_bytes / expected bytes
    ratios = []
    for pid, sc in sc_run.items():
        raw = sc.get("raw_iq_bytes")
        exp = sc.get("expected_iq_bytes")
        if exp is None and sc.get("planned_duration_s"):
            exp = int(sc.get("sample_rate_hz", 1024000) * bytes_per_sample * sc["planned_duration_s"])
        if raw is not None and exp:
            ratios.append((raw / exp, pid))
    if not ratios:
        results.append(("Size", "NOT CHECKED", "no captured pass with raw_iq_bytes"))
    else:
        low = min(ratios)
        results.append(("Size", "PASS" if low[0] >= 0.95 else "FAIL",
                        f"lowest ratio {low[0]:.4f} ({low[1]}), {len(ratios)} passes"))

    # 5. Decode: duration and coverage
    dec_rows, unfinished = [], []
    for pid, sc in sc_run.items():
        s, e = parse_utc(sc.get("decode_started_utc")), parse_utc(sc.get("decode_ended_utc"))
        if s and e:
            dur = (e - s).total_seconds()
            dec_rows.append(pid)
            if sc.get("decode_complete") is not True:
                unfinished.append(f"{pid} (progress {sc.get('decode_progress_pct')}, {dur:.0f} s)")
    if not dec_rows:
        results.append(("Decode", "NOT CHECKED", "no sidecar has decode start and end times"))
    else:
        results.append(("Decode", "FAIL" if unfinished else "PASS",
                        ("not finished: " + "; ".join(unfinished)) if unfinished else f"{len(dec_rows)} decodes finished"))

    # 6. Clean state: no in-flight or temporary files left
    leftovers = []
    for pat in TEMP_PATTERNS:
        leftovers += glob.glob(os.path.join(base, "state", pat))
        leftovers += glob.glob(os.path.join(base, "passes", "*", pat))
    leftovers = sorted(set(os.path.relpath(p, base) for p in leftovers))
    results.append(("Clean state", "FAIL" if leftovers else "PASS",
                    ", ".join(leftovers) or "no inflight, .tmp or raw_baseband_tmp files"))

    # 7. Retention: IQ gone after its delete time, still there before it
    early, late = [], []
    checked = 0
    for pid, sc in sidecars.items():
        due = parse_utc(sc.get("raw_iq_delete_after_utc"))
        if not due:
            continue
        checked += 1
        has_iq = bool(glob.glob(os.path.join(base, "passes", pid, "*.cs16")))
        if now >= due and has_iq:
            late.append(pid)
        if now < due and not has_iq:
            early.append(pid)
    if not checked:
        results.append(("Retention", "NOT CHECKED", "no sidecar has raw_iq_delete_after_utc"))
    else:
        d = []
        if late: d.append("past delete time but IQ still present: " + ", ".join(late))
        if early: d.append("IQ gone before delete time: " + ", ".join(early))
        results.append(("Retention", "FAIL" if d else "PASS", "; ".join(d) or f"{checked} passes ok at {now:%Y-%m-%dT%H:%M:%SZ}"))

    # 8. Code version
    versions = {}
    for pid, sc in sc_run.items():
        versions.setdefault(sc.get("code_version"), []).append(pid)
    if not sc_run:
        results.append(("Code version", "NOT CHECKED", "no sidecars in the run window"))
    else:
        if expected_version:
            wrong = {v: p for v, p in versions.items() if v != expected_version}
            ok = not wrong
        else:
            wrong = versions if len(versions) > 1 else {}
            ok = len(versions) == 1 and None not in versions
        detail = "; ".join(f"{v}: {len(p)} passes" for v, p in versions.items())
        results.append(("Code version", "PASS" if ok else "FAIL", detail))

    table = []
    for pid in sorted(set(sc_run) | {e.get("pass_id") for e in cat_run}):
        sc = sc_run.get(pid, {})
        frames = sc.get("cadu_frames_decoded")
        reasons = sc.get("outcome_reasons") or next(
            (e.get("outcome_reasons") for e in cat_run if e.get("pass_id") == pid), None) or []
        table.append((pid, sc.get("satellite"), sc.get("max_elevation_deg"), sc.get("outcome"),
                      ",".join(r for r in (reasons or []) if isinstance(r, str)), frames))
    return table, results


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-dir", required=True, help="folder the service ran in (has catalogue.jsonl, passes/, state/)")
    ap.add_argument("--start", help="run start, UTC ISO")
    ap.add_argument("--end", help="run end, UTC ISO")
    ap.add_argument("--pass-list", help="schedule.json copy saved before the run")
    ap.add_argument("--expected-code-version")
    ap.add_argument("--pre-aos-margin-s", type=int, default=60)
    ap.add_argument("--timing-tolerance-s", type=int, default=10)
    ap.add_argument("--now-utc", help="time to check retention against (default: now)")
    ap.add_argument("--aos-tolerance-s", type=int, default=120, help="coverage: same satellite and AOS within this many seconds")
    a = ap.parse_args(argv)
    pl = json.load(open(a.pass_list)) if a.pass_list else None
    table, results = review(a.base_dir, parse_utc(a.start), parse_utc(a.end), pl, a.expected_code_version,
                            a.pre_aos_margin_s, a.timing_tolerance_s, parse_utc(a.now_utc), aos_tol_s=a.aos_tolerance_s)
    print(f"review_run.py  base={os.path.abspath(a.base_dir)}  window={a.start} .. {a.end}")
    print()
    print(f"{'pass_id':40} {'satellite':12} {'max_el':>6} {'outcome':9} {'frames':>6}  reason")
    for pid, sat, el, oc, rs, fr in table:
        el_s = f"{el:.1f}" if isinstance(el, (int, float)) else "-"
        print(f"{str(pid):40} {str(sat):12} {el_s:>6} {str(oc):9} {str(fr if fr is not None else '-'):>6}  {rs}")
    print()
    for name, status, detail in results:
        print(f"[{status}] {name}: {detail}")
    return 1 if any(s == "FAIL" for _, s, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
