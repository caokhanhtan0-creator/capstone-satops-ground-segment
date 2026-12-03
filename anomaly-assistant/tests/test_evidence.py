"""Tests for Stage 1 deterministic evidence builder."""
import copy
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSISTANT_DIR = os.path.join(ROOT, "anomaly-assistant")
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

import check_packet  # noqa: E402
import evidence  # noqa: E402


def test_no_flags_returns_none(tmp_path):
    csv_file = tmp_path / "t.csv"
    csv_file.write_text("timestamp,batt_v\n2026-10-09 01:00:00,12.0\n", encoding="utf-8")
    pkt = evidence.build_evidence_packet(
        incident_id="INC-NONE",
        csv_path=str(csv_file),
        start_utc="2026-10-09T00:50:00Z",
        end_utc="2026-10-09T01:05:00Z",
        flags=[],
        root=str(tmp_path),
    )
    assert pkt is None


def test_missing_column_produces_no_data_without_crash(tmp_path):
    csv_file = tmp_path / "partial.csv"
    csv_file.write_text(
        "timestamp,batt_v,bus_current_a,rx_snr_db,frames_received,frames_crc_fail\n"
        "2026-10-09 01:00:00,11.8,1.2,14.0,60,0\n"
        "2026-10-09 01:01:00,11.7,1.21,13.5,60,0\n",
        encoding="utf-8",
    )
    pkt = evidence.build_evidence_packet(
        incident_id="INC-NODATA",
        csv_path="partial.csv",
        start_utc="2026-10-09T00:59:00Z",
        end_utc="2026-10-09T01:02:00Z",
        flags=[{"check": "att_rule", "channel": "attitude_rate_dps", "time_utc": "2026-10-09T01:01:00Z", "severity": "HIGH"}],
        built_at_utc="2026-10-09T01:03:00Z",
        root=str(tmp_path),
    )
    assert pkt is not None
    assert pkt["data_age_s"] == 120
    no_data_items = [e for e in pkt["evidence"] if e.get("detector_status") == "NO_DATA"]
    assert len(no_data_items) >= 1
    assert any(e.get("channel") == "attitude_rate_dps" for e in no_data_items)


def test_deterministic_and_traceable_and_tamper_detected():
    csv_rel = "anomaly-assistant/golden/data/seed101_stage1.csv"
    cmd_rel = "anomaly-assistant/golden/data/seed101_command_log_stage1.csv"
    kwargs = dict(
        incident_id="INC-SEED101-TEST",
        csv_path=csv_rel,
        command_log_path=cmd_rel,
        start_utc="2026-10-09T02:33:00Z",
        end_utc="2026-10-09T03:01:00Z",
        built_at_utc="2026-10-09T03:02:00Z",
        flags=[{
            "check": "ground_chain_rule",
            "channel": "rx_snr_db",
            "time_utc": "2026-10-09T03:01:00Z",
            "severity": "DEGRADED",
            "detector_reason": "Low SNR and CRC errors",
        }],
        root=ROOT,
    )
    p1 = evidence.build_evidence_packet(**kwargs)
    p2 = evidence.build_evidence_packet(**kwargs)
    assert p1 == p2
    assert p1["data_age_s"] == 60
    assert any(e.get("kind") == "commands" and e.get("untrusted") is True for e in p1["evidence"])
    assert check_packet.check_packet(p1, root=ROOT) == []

    # Tamper with a numeric value -> check_packet must report a problem
    tampered = copy.deepcopy(p1)
    for item in tampered["evidence"]:
        if item.get("kind") == "ground":
            ch_key = next(iter(item["channels"]))
            item["channels"][ch_key]["max"] = 999.999
            break
    assert len(check_packet.check_packet(tampered, root=ROOT)) > 0


def test_caps_and_truncation():
    csv_rel = "anomaly-assistant/golden/data/seed101_stage1.csv"
    cmd_rel = "anomaly-assistant/golden/data/seed101_command_log_stage1.csv"
    pkt = evidence.build_evidence_packet(
        incident_id="INC-CAP",
        csv_path=csv_rel,
        command_log_path=cmd_rel,
        start_utc="2026-10-09T02:33:00Z",
        end_utc="2026-10-09T03:01:00Z",
        built_at_utc="2026-10-09T03:02:00Z",
        max_evidence_items=2,
        max_packet_chars=1200,
        flags=[
            {"check": "r1", "channel": "rx_snr_db", "time_utc": "2026-10-09T02:55:00Z", "severity": "WARN"},
            {"check": "r2", "channel": "rx_snr_db", "time_utc": "2026-10-09T02:58:00Z", "severity": "WARN"},
            {"check": "r3", "channel": "rx_snr_db", "time_utc": "2026-10-09T03:01:00Z", "severity": "WARN"},
        ],
        root=ROOT,
    )
    assert len(pkt["evidence"]) <= 2
    assert len(json.dumps(pkt, indent=1)) <= 1200
    assert any(x.startswith("truncated_low_priority_items:") for x in pkt["not_available"])


def test_flag_adapter_on_session19_stage1_data():
    import sys
    import pandas as pd

    hm_dir = os.path.join(ROOT, "health-monitoring")
    if hm_dir not in sys.path:
        sys.path.insert(0, hm_dir)
    import health_check as hc

    csv_rel = "anomaly-scenario/stages/stage1.csv"
    df = pd.read_csv(os.path.join(ROOT, csv_rel))
    base, thresh = hc.load_config()
    raw_flags = hc.run_health_checks(df, base, thresh)
    adapted = evidence.adapt_health_check_flags(raw_flags, csv_path=csv_rel, root=ROOT)

    assert len(adapted) >= 1
    att_flags = [f for f in adapted if f["check"] == "attitude_step_rule" and f["channel"] == "attitude_rate_dps"]
    assert len(att_flags) == 1
    flg = att_flags[0]
    assert flg["severity"] == "OUT_OF_RANGE"
    assert flg["time_utc"].startswith("2026-10-09T")
    assert flg["detector_reason"]
    assert flg["source_ref"].startswith("anomaly-scenario/stages/stage1.csv:")

    ctx = evidence.select_incident_context(df, csv_rel, root=ROOT)
    assert ctx["detector_no_data"] is False
    assert ctx["incident_id"]
    pkt = evidence.build_evidence_packet(
        incident_id=ctx["incident_id"],
        csv_path=csv_rel,
        start_utc=ctx["start_utc"],
        end_utc=ctx["end_utc"],
        flags=ctx["flags"],
        other_flags=ctx["other_flags"],
        command_log_path="anomaly-scenario/stages/command_log_stage1.csv",
        baseline_path=ctx["baseline"],
        root=ROOT,
    )
    assert pkt is not None
    assert check_packet.check_packet(pkt, root=ROOT) == []


def test_pruning_drops_commands_and_summary_before_ground():
    pkt = evidence.build_evidence_packet(
        incident_id="INC-PRUNE-PRIORITY",
        csv_path="anomaly-scenario/stages/stage1.csv",
        start_utc="2026-10-09T01:38:00Z",
        end_utc="2026-10-09T02:06:00Z",
        flags=[{
            "check": "attitude_step_rule",
            "channel": "attitude_rate_dps",
            "time_utc": "2026-10-09T02:05:00Z",
            "severity": "OUT_OF_RANGE",
            "detector_reason": "step",
        }],
        command_log_path="anomaly-scenario/stages/command_log_stage1.csv",
        other_flags=[{"check": "other_rule"}],
        max_evidence_items=3,
        root=ROOT,
    )
    assert pkt is not None
    kinds = [e["kind"] for e in pkt["evidence"]]
    assert kinds == ["flag", "stat", "ground"]
    assert any("truncated_low_priority_items:flag_summary,commands" in s for s in pkt["not_available"])
