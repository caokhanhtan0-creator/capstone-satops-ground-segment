"""check_packet.py passes every committed packet and fails each kind of broken copy."""
import copy, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
AA = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, AA)
from check_packet import check_packet  # noqa: E402

PACKETS = sorted(glob.glob(os.path.join(AA, "golden", "packets", "*.json"))) + [os.path.join(AA, "evidence_packet_example.json")]


def load(name):
    return json.load(open(os.path.join(AA, "golden", "packets", name + ".json"), encoding="utf-8"))


def test_every_committed_packet_is_traceable():
    assert len(PACKETS) >= 8
    for p in PACKETS:
        problems = check_packet(json.load(open(p, encoding="utf-8")))
        assert problems == [], (p, problems)


def _item(pk, kind):
    return next(e for e in pk["evidence"] if e["kind"] == kind)


def test_wrong_number_is_found():
    pk = load("case1_spacecraft")
    _item(pk, "stat")["channels"]["attitude_rate_dps"]["median"] = 0.02
    assert any("median" in m for m in check_packet(pk))


def test_wrong_line_range_is_found():
    pk = load("case1_spacecraft")
    _item(pk, "stat")["source"]["first_line"] = 90      # medians no longer match these lines
    assert check_packet(pk)


def test_wrong_source_line_text_is_found():
    pk = load("case1_spacecraft")
    _item(pk, "flag")["ref_expect"][0]["ref"] = "health-monitoring/thresholds.json:9"   # the old mistake
    assert any("does not contain" in m for m in check_packet(pk))


def test_data_age_must_follow_the_replay_clock():
    pk = load("case1_spacecraft")
    pk["data_age_s"] = 3748980                            # the number in the first example packet
    assert any("data_age_s" in m for m in check_packet(pk))


def test_flag_summary_is_recounted():
    pk = load("case1_spacecraft")
    _item(pk, "flag_summary")["counts_by_check"]["large_residual"] = 1
    assert any("counts_by_check" in m for m in check_packet(pk))


def test_limits_and_ids_are_enforced():
    pk = load("case1_spacecraft")
    pk["limits"]["max_evidence_items"] = 3
    pk["limits"]["max_packet_chars"] = 500
    pk["evidence"][1]["id"] = "E7"
    msgs = " ".join(check_packet(pk))
    assert "max_evidence_items" in msgs and "max_packet_chars" in msgs and "ids must be" in msgs
