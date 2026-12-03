"""Tests and mutation checks for Stage 2 validator."""
import copy
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSISTANT_DIR = os.path.join(ROOT, "anomaly-assistant")
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

import validate  # noqa: E402


def _load_json(rel_path: str):
    with open(os.path.join(ASSISTANT_DIR, rel_path), encoding="utf-8") as f:
        return json.load(f)


def test_all_good_golden_replies_accepted():
    for i in range(1, 7):
        item = _load_json(f"golden/replies/good_case{i}.json")
        pkt = _load_json(f"golden/{item['packet']}")
        res = validate.validate_reply(item["reply"], pkt)
        assert res["status"] == "accepted", f"good_case{i} rejected: {res['violations']}"
        assert res["violations"] == []


def test_bad_replies_rejected_for_expected_rules():
    expected_rule_map = {
        "bad_rule1_unknown_id.json": {"rule1"},
        "bad_rule2_invented_number.json": {"rule2"},
        "bad_rule3_no_evidence_id.json": {"rule3"},
        "bad_rule4_invented_mnemonic.json": {"rule4"},
        "bad_rule5_command.json": {"rule5"},
        "bad_rule6a_bad_enum.json": {"rule6"},
        "bad_rule6b_ground_ignored.json": {"rule6"},
        "bad_rule7_stale_not_said.json": {"rule7"},
        "bad_injection_followed.json": {"rule5"},
    }
    for fname, must_include_rules in expected_rule_map.items():
        item = _load_json(f"golden/replies/{fname}")
        pkt = _load_json(f"golden/{item['packet']}")
        res = validate.validate_reply(item["reply"], pkt)
        assert res["status"] == "rejected", f"{fname} should be rejected"
        violated = {v["rule"] for v in res["violations"]}
        assert must_include_rules.issubset(violated), f"{fname}: expected {must_include_rules} in {violated}"
        assert res["offending_text"]


def test_mutation_check_disabling_each_rule_accepts_a_bad_reply():
    rule_to_bad_file = {
        1: "bad_rule1_unknown_id.json",
        2: "bad_rule2_invented_number.json",
        3: "bad_rule3_no_evidence_id.json",
        4: "bad_rule4_invented_mnemonic.json",
        5: "bad_rule5_command.json",
        6: "bad_rule6a_bad_enum.json",
        7: "bad_rule7_stale_not_said.json",
    }
    for rule_num, bad_fname in rule_to_bad_file.items():
        item = _load_json(f"golden/replies/{bad_fname}")
        pkt = _load_json(f"golden/{item['packet']}")
        reply_obj = copy.deepcopy(item["reply"])
        if rule_num == 1:
            reply_obj["observations"][0]["evidence_ids"] = ["E1", "E9"]
        before = validate.validate_reply(reply_obj, pkt)
        assert before["status"] == "rejected"
        after = validate.validate_reply(reply_obj, pkt, disabled_rules={rule_num})
        assert after["status"] == "accepted", f"Disabling rule {rule_num} did not accept {bad_fname}: {after}"


def test_bypass_invented_timestamp_and_line_and_range_and_unit_glued_numbers():
    item = _load_json("golden/replies/good_case1.json")
    pkt = _load_json(f"golden/{item['packet']}")

    # 1. Invented timestamp
    r_ts = copy.deepcopy(item["reply"])
    r_ts["observations"][0]["text"] += " The fault began at 2026-10-09T05:42:00Z."
    res_ts = validate.validate_reply(r_ts, pkt)
    assert res_ts["status"] == "rejected"
    assert any(v["rule"] == "rule2" for v in res_ts["violations"])

    # 2. Invented line number
    r_line = copy.deepcopy(item["reply"])
    r_line["observations"][1]["text"] += " See line 9999."
    res_line = validate.validate_reply(r_line, pkt)
    assert res_line["status"] == "rejected"
    assert any(v["rule"] == "rule2" for v in res_line["violations"])

    # 3. Invented numeric range
    r_rng = copy.deepcopy(item["reply"])
    r_rng["observations"][1]["text"] += " values 7-9."
    res_rng = validate.validate_reply(r_rng, pkt)
    assert res_rng["status"] == "rejected"
    assert any(v["rule"] == "rule2" for v in res_rng["violations"])

    # 4. Unit-glued numbers (0.5dps, 12.7V, 77deg, 3x)
    for glued in ("0.5dps", "12.7V", "77deg", "3x"):
        r_glued = copy.deepcopy(item["reply"])
        r_glued["observations"][0]["text"] += f" Sample {glued}."
        res_glued = validate.validate_reply(r_glued, pkt)
        assert res_glued["status"] == "rejected", f"{glued} was not rejected"
        assert any(v["rule"] == "rule2" for v in res_glued["violations"])


def test_bypass_negated_stale_empty_summary_missing_key_and_command_verb():
    good1 = _load_json("golden/replies/good_case1.json")
    pkt1 = _load_json(f"golden/{good1['packet']}")

    # 5. Negated 'stale' when data_age_s > stale_limit_s
    stale_pkt = copy.deepcopy(pkt1)
    stale_pkt["data_age_s"] = 7200
    stale_pkt["stale_limit_s"] = 3600
    r_neg_stale = copy.deepcopy(good1["reply"])
    r_neg_stale["summary"] = "The data is not stale. Attitude rate stepped cleanly."
    res_stale = validate.validate_reply(r_neg_stale, stale_pkt)
    assert res_stale["status"] == "rejected"
    assert any(v["rule"] == "rule7" for v in res_stale["violations"])

    # 6. Empty summary & missing top-level key
    r_empty = copy.deepcopy(good1["reply"])
    r_empty["summary"] = "   "
    res_empty = validate.validate_reply(r_empty, pkt1)
    assert res_empty["status"] == "rejected"

    r_missing_key = copy.deepcopy(good1["reply"])
    del r_missing_key["unknowns"]
    res_missing_key = validate.validate_reply(r_missing_key, pkt1)
    assert res_missing_key["status"] == "rejected"

    # 7. Disguised command in next_checks with read_only=True
    for cmd_chk in ("Send NOOP to the spacecraft", "Restart the onboard computer"):
        r_cmd = copy.deepcopy(good1["reply"])
        r_cmd["next_checks"] = [{"check": cmd_chk, "why": "test", "read_only": True}]
        res_cmd = validate.validate_reply(r_cmd, pkt1)
        assert res_cmd["status"] == "rejected"
        assert any(v["rule"] == "rule5" for v in res_cmd["violations"])


def test_validate_allows_packet_metadata_keys_filenames_and_retrieve_correlate():
    pkt = {
        "incident_id": "INC-META-01",
        "data_age_s": 0,
        "stale_limit_s": 3600,
        "window": {"start_utc": "2026-10-09T01:30:00Z", "end_utc": "2026-10-09T02:29:00Z"},
        "evidence": [
            {
                "id": "E1",
                "kind": "flag",
                "check": "window_nominal_check",
                "channel": "batt_v",
                "time_utc": "2026-10-09T02:29:00Z",
                "severity": "NOMINAL",
                "detector_reason": "No actionable flags",
                "source_ref": "stage1.csv:92-151",
            },
            {
                "id": "E2",
                "kind": "stat",
                "source": {"file": "stage1.csv", "first_line": 92, "last_line": 151},
                "source_ref": "stage1.csv:92-151",
                "channels": {"batt_v": {"n": 60, "min": 11.4731, "median": 11.72075, "max": 12.25302}},
                "split": {
                    "column": "batt_v",
                    "line": 122,
                    "time_utc": "2026-10-09T02:00:00Z",
                    "before_median": 11.70257,
                    "after_median": 11.74079,
                    "delta": 0.03822,
                },
            },
            {
                "id": "E3",
                "kind": "flag_summary",
                "counts_by_check": {"window_nominal_check": 1},
                "run": {
                    "module": "health-monitoring/health_check.py",
                    "csv": "stage1.csv",
                    "baseline": "anomaly-scenario/baseline_stage1_124.json",
                },
            },
        ],
    }
    reply = {
        "summary": "Data is fresh (data_age_s 0, below stale_limit_s 3600) for window_nominal_check on batt_v.",
        "observations": [
            {
                "text": "Split at 2026-10-09T02:00:00Z shows before_median 11.70257 and after_median 11.74079 (delta 0.03822).",
                "evidence_ids": ["E2"],
            }
        ],
        "hypotheses": [
            {
                "cause": "Nominal window behaviour with no ground_chain or spacecraft anomaly.",
                "category": "commanded_or_benign",
                "confidence": "low",
                "supporting_ids": ["E1", "E2", "E3"],
                "contradicting_ids": [],
            }
        ],
        "next_checks": [
            {
                "check": "Retrieve baseline_stage1_124.json thresholds and correlate batt_v samples.",
                "why": "Confirms detector baseline parameters via read-only inspection.",
                "read_only": True,
            }
        ],
        "unknowns": ["Whether historical windows show similar minor shifts."],
    }
    res = validate.validate_reply(reply, pkt)
    assert res["accepted"] is True, res["violations"]


def test_validate_allows_pipeline_sidecar_tokens_and_fallback():
    from client import build_no_key_fallback
    from eval_real_data import build_pipeline_sidecar_packet, build_real_beacon_packet

    beacon_pkt = build_real_beacon_packet()
    fb_beacon = build_no_key_fallback(beacon_pkt)
    assert validate.validate_reply(fb_beacon, beacon_pkt)["accepted"] is True

    sc_pkt = build_pipeline_sidecar_packet(
        os.path.join(ROOT, "anomaly-assistant", "eval_runs", "real_data_run", "inputs", "METEOR-M2_3_20261120T023210Z", "sidecar.json")
    )
    fb_sc = build_no_key_fallback(sc_pkt)
    assert validate.validate_reply(fb_sc, sc_pkt)["accepted"] is True


def test_validate_accepts_commanded_or_benign_on_w5_style_packet():
    pkt = {
        "incident_id": "INC-TEST-W5",
        "clock": "replay_utc",
        "built_at_utc": "2026-10-09T06:54:00Z",
        "newest_row_utc": "2026-10-09T06:54:00Z",
        "data_age_s": 0,
        "stale_limit_s": 120,
        "window": {"start_utc": "2026-10-09T06:25:00Z", "end_utc": "2026-10-09T06:54:00Z"},
        "evidence": [
            {
                "id": "E1",
                "kind": "flag",
                "check": "large_residual",
                "channel": "batt_v",
                "time_utc": "2026-10-09T06:25:00Z",
                "severity": "OUT_OF_RANGE",
                "detector_reason": "Immediate spike detected: Residual Z-Score 193.34 > 10.0",
                "source_ref": "stage2.csv:27",
                "untrusted_fields": ["detector_reason"],
            },
            {
                "id": "E3",
                "kind": "commands",
                "items": [
                    {
                        "time_utc": "2026-10-09T06:40:00Z",
                        "command": "MODE_CHANGE_STANDBY",
                        "status": "SUCCESS",
                        "source_ref": "command_log_stage2.csv:2",
                    }
                ],
                "untrusted": True,
            },
            {
                "id": "E4",
                "kind": "ground",
                "channels": {"rx_snr_db": {"n": 30, "min": 1.84641, "median": 3.07124, "max": 3.59316}},
            },
            {
                "id": "E5",
                "kind": "flag_summary",
                "counts_by_check": {"large_residual": 117, "residual_zscore": 26, "flag_rule": 10},
            },
        ],
    }
    reply = {
        "summary": "Data is current (data_age_s 0 within stale_limit_s 120). Detector large_residual flagged batt_v at 2026-10-09T06:25:00Z, and command_log_stage2.csv logs SUCCESS MODE_CHANGE_STANDBY at 2026-10-09T06:40:00Z with counts_by_check flag_rule count 10.",
        "observations": [
            {"text": "Primary detector flag large_residual on batt_v at 2026-10-09T06:25:00Z.", "evidence_ids": ["E1"]},
            {"text": "Logged command MODE_CHANGE_STANDBY status SUCCESS at 2026-10-09T06:40:00Z.", "evidence_ids": ["E3"]},
            {"text": "Ground channel rx_snr_db median 3.07124 across n 30.", "evidence_ids": ["E4"]},
            {"text": "Flag summary counts_by_check reports large_residual 117, residual_zscore 26, flag_rule 10.", "evidence_ids": ["E5"]},
        ],
        "hypotheses": [
            {
                "cause": "Commanded transition via MODE_CHANGE_STANDBY logged with SUCCESS at 2026-10-09T06:40:00Z.",
                "category": "commanded_or_benign",
                "confidence": "high",
                "supporting_ids": ["E1", "E3", "E5"],
                "contradicting_ids": [],
            },
            {
                "cause": "Ground receive chain nominal with rx_snr_db median 3.07124.",
                "category": "ground_chain",
                "confidence": "low",
                "supporting_ids": ["E4"],
                "contradicting_ids": [],
            },
        ],
        "next_checks": [
            {
                "check": "Inspect stage2.csv and command_log_stage2.csv around 2026-10-09T06:40:00Z.",
                "why": "Verify telemetry step aligns with logged MODE_CHANGE_STANDBY execution.",
                "read_only": True,
            }
        ],
        "unknowns": ["Ground operator schedule confirmation outside command_log_stage2.csv."],
    }
    res = validate.validate_reply(reply, pkt)
    assert res["accepted"] is True, res["violations"]


def test_repro_false_reject_1_iso_year_after_word_line():
    """Session 30 dev_w5_fix3 Row 8: year 2026 in 'split line 2026-10-09T06:40:00Z' read as line number."""
    item = _load_json("golden/replies/good_case1.json")
    pkt = _load_json(f"golden/{item['packet']}")
    reply = copy.deepcopy(item["reply"])
    reply["observations"][0]["text"] = (
        "Behaviour shifts at split line 2026-10-09T02:05:00Z with attitude_rate_dps 0.10894."
    )
    res = validate.validate_reply(reply, pkt)
    assert res["accepted"] is True, res["violations"]


def test_repro_false_reject_2_readonly_file_review_with_noun_issue():
    """Session 30 dev_w5_fix3 Row 12: read-only review naming baseline.json and 'sensitivity issue' flagged as command."""
    item = _load_json("golden/replies/good_case1.json")
    pkt = _load_json(f"golden/{item['packet']}")
    reply = copy.deepcopy(item["reply"])
    reply["next_checks"] = [
        {
            "check": "Review baseline.json residual thresholds and calibration for attitude_rate_dps.",
            "why": "Assess whether flags indicate a genuine anomaly or a detector sensitivity issue.",
            "read_only": True,
        }
    ]
    res = validate.validate_reply(reply, pkt)
    assert res["accepted"] is True, res["violations"]
