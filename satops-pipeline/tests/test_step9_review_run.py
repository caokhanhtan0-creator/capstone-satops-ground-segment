"""review_run.py: each invariant passes on a clean run and fails on the fault it is meant to catch."""
import os, json, shutil, tempfile
from datetime import datetime, timezone
import review_run, supervisor
from shared import atomic_write_json

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_EXAMPLE = os.path.join(HERE, "..", "config", "config.example.json")
START, END = "2026-11-19T17:00:00Z", "2026-11-21T17:00:00Z"
NOW = datetime(2026, 11, 21, 18, 0, tzinfo=timezone.utc)
VER = "7074435c03883aad68f44f4ef0bd1060034ce63b"


def _sidecar(pid, aos, outcome="FAILED", reasons=("no_signal_lock_or_flat_image",), **kw):
    sc = {"pass_id": pid, "satellite": "METEOR-M2 3", "aos_utc": aos, "max_elevation_deg": 45.0,
          "triggered_at_utc": aos.replace(":00Z", ":00Z"), "planned_duration_s": 900,
          "sample_rate_hz": 1024000, "raw_iq_bytes": 1024000 * 4 * 900,
          "expected_iq_bytes": 1024000 * 4 * 900, "decode_started_utc": aos,
          "decode_ended_utc": aos, "decode_complete": True, "decode_progress_pct": 100.0,
          "outcome": outcome, "outcome_reasons": list(reasons), "code_version": VER,
          "raw_iq_delete_after_utc": "2026-11-28T00:00:00Z", "cadu_frames_decoded": 0}
    # trigger 60 s before AOS
    t = datetime.fromisoformat(aos.replace("Z", "+00:00")).timestamp() - 60
    sc["triggered_at_utc"] = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sc.update(kw)
    return sc


def _run(passes):
    """passes: list of sidecar dicts. Writes a run folder like the service does."""
    td = tempfile.mkdtemp()
    os.makedirs(os.path.join(td, "state"))
    with open(os.path.join(td, "catalogue.jsonl"), "w") as cat:
        for sc in passes:
            pdir = os.path.join(td, "passes", sc["pass_id"])
            os.makedirs(pdir, exist_ok=True)
            atomic_write_json(os.path.join(pdir, "sidecar.json"), sc)
            open(os.path.join(pdir, "raw_baseband.cs16"), "wb").write(b"\0" * 16)
            cat.write(json.dumps({k: sc.get(k) for k in ("pass_id", "satellite", "aos_utc", "outcome",
                                                         "outcome_reasons", "max_elevation_deg", "code_version")}) + "\n")
    plist = {"passes": [{"pass_id": sc["pass_id"], "aos_utc": sc["aos_utc"], "status": "SCHEDULED"} for sc in passes]}
    return td, plist


def _status(results, name):
    return [s for n, s, _ in results if n == name][0]


def _good():
    return [_sidecar("A", "2026-11-19T19:20:00Z"), _sidecar("B", "2026-11-20T02:33:00Z")]


def _review(td, plist, **kw):
    return review_run.review(td, review_run.parse_utc(START), review_run.parse_utc(END), plist, VER, now=NOW, **kw)[1]


def test_clean_run_all_pass():
    td, plist = _run(_good())
    res = _review(td, plist)
    assert all(s == "PASS" for _, s, _ in res), res


def test_missing_and_duplicate_pass_fail_coverage():
    td, plist = _run(_good())
    plist["passes"].append({"pass_id": "C", "aos_utc": "2026-11-20T13:45:00Z", "status": "SCHEDULED"})
    with open(os.path.join(td, "catalogue.jsonl"), "a") as f:
        f.write(json.dumps({"pass_id": "A", "aos_utc": "2026-11-19T19:20:00Z", "outcome": "FAILED",
                            "outcome_reasons": ["x"]}) + "\n")
    res = _review(td, plist)
    detail = [d for n, s, d in res if n == "Coverage"][0]
    assert _status(res, "Coverage") == "FAIL" and "missing: C" in detail and "more than once: A" in detail


def test_no_pass_list_is_not_checked_not_pass():
    td, _ = _run(_good())
    assert _status(_review(td, None), "Coverage") == "NOT CHECKED"


def test_failed_without_reason():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", reasons=())])
    assert _status(_review(td, plist), "One outcome") == "FAIL"


def test_late_trigger():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", triggered_at_utc="2026-11-19T19:19:30Z")])
    assert _status(_review(td, plist), "Timing") == "FAIL"


def test_short_capture():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", raw_iq_bytes=1024000 * 4 * 400)])
    assert _status(_review(td, plist), "Size") == "FAIL"


def test_unfinished_decode():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", decode_complete=False, decode_progress_pct=46.0)])
    assert _status(_review(td, plist), "Decode") == "FAIL"


def test_leftover_inflight_file():
    td, plist = _run(_good())
    open(os.path.join(td, "state", "inflight_A.json"), "w").write("{}")
    assert _status(_review(td, plist), "Clean state") == "FAIL"


def test_retention_both_directions():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", raw_iq_delete_after_utc="2026-11-21T00:00:00Z")])
    assert _status(_review(td, plist), "Retention") == "FAIL"          # past due, IQ still there
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z")])
    os.remove(os.path.join(td, "passes", "A", "raw_baseband.cs16"))
    assert _status(_review(td, plist), "Retention") == "FAIL"          # deleted before due


def test_wrong_code_version():
    td, plist = _run([_sidecar("A", "2026-11-19T19:20:00Z", code_version="9c846d7aaaa")])
    assert _status(_review(td, plist), "Code version") == "FAIL"


def test_passes_outside_window_are_ignored():
    old = _sidecar("OLD", "2026-11-19T06:52:04Z", reasons=())   # Session 23 attended pass, bad on purpose
    td, plist = _run(_good() + [old])
    plist["passes"] = [p for p in plist["passes"] if p["pass_id"] != "OLD"]
    assert _status(_review(td, plist), "One outcome") == "PASS"


def test_reads_a_folder_written_by_the_real_supervisor():
    # End to end: let execute_pass write a pass the way the service does, then review it.
    td = tempfile.mkdtemp()
    os.makedirs(os.path.join(td, "state")); os.makedirs(os.path.join(td, "passes"))
    cfg = os.path.join(td, "config.json")
    shutil.copy(CFG_EXAMPLE, cfg)
    item = {"pass_id": "E2E", "satellite": "METEOR-M2 3", "norad_id": 57166, "frequency_hz": 137900000,
            "pipeline_id": "meteor_m2-x_lrpt", "aos_utc": "2026-11-20T00:00:00Z",
            "los_utc": "2026-11-20T00:10:00Z", "max_elevation_deg": 40.0}
    w = supervisor.execute_pass(td, cfg, item,
                                cap_override="python3 -c \"open('{out_file}','wb').write(b'x'*4096)\"",
                                dec_override="true", force_sync=True, min_free_gib=0, code_ver=VER, fast_dry=True)
    if w is not None:
        w.join(timeout=60)
    table, res = review_run.review(td, None, None, None, VER, now=NOW)
    assert [row[0] for row in table] == ["E2E"]
    assert table[0][3] in review_run.OUTCOMES and table[0][4]          # an outcome and a reason
    assert _status(res, "One outcome") == "PASS"
    assert _status(res, "Code version") == "PASS"
    assert _status(res, "Clean state") == "PASS"
    assert _status(res, "Size") == "FAIL"                              # 4 KB fake capture is caught


def test_coverage_matches_a_pass_whose_aos_moved_a_few_seconds():
    td, plist = _run(_good())
    plist["passes"][0]["pass_id"] = "METEOR-M2_3_20261119T191957Z"
    plist["passes"][0]["aos_utc"] = "2026-11-19T19:19:57Z"   # plan used a newer TLE
    plist["passes"][0]["satellite"] = "METEOR-M2 3"
    assert _status(_review(td, plist), "Coverage") == "PASS"


def test_reconstructed_pass_list_from_committed_tles():
    import reconstruct_pass_list as rp
    cfg = json.load(open(CFG_EXAMPLE))
    tle = os.path.join(HERE, "..", "evidence", "tle_2026-11-19.txt")
    out = rp.reconstruct(cfg, tle, review_run.parse_utc("2026-11-19T17:08:06Z"), review_run.parse_utc("2026-11-21T17:08:06Z"))
    sched = [p for p in out["passes"] if p["status"] == "SCHEDULED"]
    assert out["reconstructed"] is True
    assert sched and all(p["max_elevation_deg"] >= 30.0 for p in sched)
    assert all("2026-11-19T17:08:06Z" <= p["aos_utc"] <= "2026-11-21T17:08:06Z" for p in out["passes"])
