"""Tests for Part C evaluation harness (--dry-run) and independent number checker."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ASSISTANT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(ASSISTANT_DIR, ".."))
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

import check_invented_numbers  # noqa: E402
import evaluate_assistant  # noqa: E402


def test_independent_number_checker_catches_invented_and_allows_packet_numbers():
    pkt = json.load(open(os.path.join(ASSISTANT_DIR, "golden", "packets", "case1_spacecraft.json"), encoding="utf-8"))
    good = json.load(open(os.path.join(ASSISTANT_DIR, "golden", "replies", "good_case1.json"), encoding="utf-8"))["reply"]
    assert check_invented_numbers.find_invented_numbers(good, pkt) == []

    bad = json.loads(json.dumps(good))
    bad["summary"] += " Delta reached 0.487dps at E1."
    inv = check_invented_numbers.find_invented_numbers(bad, pkt)
    assert len(inv) == 1
    assert inv[0]["value"] == 0.487


def test_evaluate_assistant_dry_run_end_to_end(tmp_path):
    out_dir = tmp_path / "dry_out"
    cmd = [
        sys.executable,
        os.path.join(ASSISTANT_DIR, "evaluate_assistant.py"),
        "--seeds",
        "101,102",
        "--repeats",
        "2",
        "--out-dir",
        str(out_dir),
        "--dry-run",
        "--daily-cap",
        "50",
    ]
    subprocess.run(cmd, check=True, cwd=REPO_ROOT)

    runs_file = out_dir / "runs.jsonl"
    scores_file = out_dir / "scores.json"
    assert runs_file.is_file()
    assert scores_file.is_file()

    records = [json.loads(line) for line in runs_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    # 2 seeds x 5 fixed windows x 2 repeats = 20 runs
    assert len(records) == 20
    for rec in records:
        assert rec["status"] == "accepted"
        assert rec["invented_numbers"] == 0
        # Ensure key.json content was never leaked into the packet
        pkt_str = json.dumps(rec["packet"])
        assert "fault_family" not in pkt_str
        assert "onset_minute" not in pkt_str

    scores = json.loads(scores_file.read_text(encoding="utf-8"))
    assert scores["total_runs"] == 20
    assert scores["accepted_runs"] == 20
    assert scores["invented_numbers_in_accepted_replies"] == 0
    assert scores["run_to_run_spread"]["summary"] == "10 of 10"

    audit_rep = check_invented_numbers.audit_runs_file(str(runs_file))
    assert audit_rep["accepted_replies_checked"] == 20
    assert audit_rep["invented_number_count"] == 0
