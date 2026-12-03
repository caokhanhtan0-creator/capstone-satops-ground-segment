"""Tests for Stage 4 model client, fallback, daily cap, audit log, and secret hygiene."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from types import SimpleNamespace

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSISTANT_DIR = os.path.join(ROOT, "anomaly-assistant")
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

import client  # noqa: E402
import validate  # noqa: E402


class _FakeRateLimitError(Exception):
    request_id = "req_rl_1"
    status_code = 429


class _FakeTimeoutError(Exception):
    request_id = "req_to_1"


class _FakeConnError(Exception):
    request_id = "req_conn_1"


class _FakeStatusError(Exception):
    request_id = "req_stat_1"

    def __init__(self, msg: str, status_code: int = 500):
        super().__init__(msg)
        self.status_code = status_code


def _load_golden(name: str):
    p = os.path.join(ASSISTANT_DIR, "golden", name)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def test_no_sk_ant_key_in_git_tracked_files():
    forbidden_prefix = b"sk-" + b"ant-"
    tracked = subprocess.check_output(
        ["git", "-C", ROOT, "ls-files"], text=True
    ).splitlines()
    for rel in tracked:
        full = os.path.join(ROOT, rel)
        if not os.path.isfile(full):
            continue
        data = open(full, "rb").read()
        assert forbidden_prefix not in data, f"Found forbidden key prefix in tracked file {rel}"


def test_config_file_pins_model_id_and_reason():
    cfg = client.load_config()
    assert cfg["model_id"] == "claude-haiku-4-5-20251001"
    assert isinstance(cfg["daily_call_cap"], int) and cfg["daily_call_cap"] > 0
    assert cfg.get("model_selection_reason")


def test_no_key_fallback_passes_validator_for_golden_packets(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    audit_path = str(tmp_path / "audit.jsonl")
    cap_path = str(tmp_path / "cap.json")
    for pkt_name in ("packets/case1_spacecraft.json", "packets/case1_stale.json", "packets/case2_ground.json"):
        pkt = _load_golden(pkt_name)
        fb = client.build_no_key_fallback(pkt)
        v = validate.validate_reply(fb, pkt)
        assert v["accepted"], f"Fallback rejected for {pkt_name}: {v['violations']}"

    res = client.run_assistant(
        _load_golden("packets/case1_spacecraft.json"),
        audit_log_path=audit_path,
        cap_state_path=cap_path,
    )
    assert res["failure_reason"] == "missing_key"
    assert res["fallback_used"] is True
    assert res["status"] == "fallback_accepted"
    lines = open(audit_path, encoding="utf-8").read().strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert (b"sk-" + b"ant-").decode("ascii") not in lines[0]
    assert rec["failure_reason"] == "missing_key"


def test_fake_client_success_rejected_raw_reply_and_error_cases(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    fake_sdk_mod = client.anthropic or SimpleNamespace()
    monkeypatch.setattr(client, "anthropic", fake_sdk_mod)
    monkeypatch.setattr(client.anthropic, "RateLimitError", _FakeRateLimitError, raising=False)
    monkeypatch.setattr(client.anthropic, "APITimeoutError", _FakeTimeoutError, raising=False)
    monkeypatch.setattr(client.anthropic, "APIConnectionError", _FakeConnError, raising=False)
    monkeypatch.setattr(client.anthropic, "APIStatusError", _FakeStatusError, raising=False)

    pkt = _load_golden("packets/case1_spacecraft.json")
    good_reply_obj = _load_golden("replies/good_case1.json")["reply"]
    bad_reply_obj = _load_golden("replies/bad_rule2_invented_number.json")["reply"]
    audit_path = str(tmp_path / "audit.jsonl")
    cap_path = str(tmp_path / "cap.json")

    queue: list[object] = [
        SimpleNamespace(
            id="msg_01ABC",
            _request_id="req_011XYZ",
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=320, output_tokens=190),
            content=[SimpleNamespace(type="text", text=json.dumps(good_reply_obj))],
        ),
        SimpleNamespace(
            id="msg_02REJ",
            _request_id="req_022REJ",
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=310, output_tokens=180),
            content=[SimpleNamespace(type="text", text=json.dumps(bad_reply_obj))],
        ),
        SimpleNamespace(
            id="msg_2",
            _request_id="req_2",
            stop_reason="max_tokens",
            usage=SimpleNamespace(input_tokens=300, output_tokens=2048),
            content=[SimpleNamespace(type="text", text="{")],
        ),
        SimpleNamespace(
            id="msg_3",
            _request_id="req_3",
            stop_reason="refusal",
            usage=SimpleNamespace(input_tokens=300, output_tokens=50),
            content=[],
        ),
        SimpleNamespace(
            id="msg_4",
            _request_id="req_4",
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=300, output_tokens=50),
            content=[SimpleNamespace(type="text", text="not valid json")],
        ),
        _FakeTimeoutError("timed out"),
        _FakeRateLimitError("rate limited"),
        _FakeConnError("conn failed"),
        _FakeStatusError("unauthorized", status_code=401),
        _FakeStatusError("server error", status_code=500),
    ]

    class _FakeMessages:
        def create(self, **kwargs):
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    class _FakeClient:
        def __init__(self, api_key=None, timeout=None):
            self.messages = _FakeMessages()

    cfg = {"daily_call_cap": 100}
    r1 = client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)
    assert r1["status"] == "accepted"
    assert r1["request_id"] == "req_011XYZ"
    assert r1["message_id"] == "msg_01ABC"
    assert r1["usage"]["input_tokens"] == 320

    r_rej = client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)
    assert r_rej["status"] == "rejected"
    assert r_rej["reply"] is None

    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "max_tokens"
    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "refusal"
    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "invalid_json"
    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "timeout"
    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "rate_limit"
    assert client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)["failure_reason"] == "connection_error"

    r_401 = client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)
    assert r_401["failure_reason"] == "api_error"
    assert r_401["status_code"] == 401

    r_500 = client.run_assistant(pkt, config=cfg, client_factory=_FakeClient, audit_log_path=audit_path, cap_state_path=cap_path)
    assert r_500["failure_reason"] == "api_error"
    assert r_500["status_code"] == 500

    audit_records = [json.loads(line) for line in open(audit_path, encoding="utf-8").read().splitlines()]
    # Check F4: request_id vs message_id separated on success
    assert audit_records[0]["request_id"] == "req_011XYZ"
    assert audit_records[0]["message_id"] == "msg_01ABC"
    # Check F5.3: raw_reply stored in audit record when rejected
    assert audit_records[1]["status"] == "rejected"
    assert audit_records[1]["raw_reply"] is not None
    assert "0.487" in audit_records[1]["raw_reply"]
    # Check F5.2: status_code stored for 401 and 500
    assert audit_records[-2]["status_code"] == 401
    assert audit_records[-1]["status_code"] == 500


def test_daily_cap_blocks_without_calling_client(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    pkt = _load_golden("packets/case1_spacecraft.json")
    audit_path = str(tmp_path / "audit.jsonl")
    cap_path = str(tmp_path / "cap.json")
    calls = {"n": 0}

    class _CountingMessages:
        def create(self, **kwargs):
            calls["n"] += 1
            raise AssertionError("Should not be called when daily cap is reached")

    class _CountingClient:
        def __init__(self, api_key=None, timeout=None):
            self.messages = _CountingMessages()

    cfg = {"daily_call_cap": 0}
    res = client.run_assistant(pkt, config=cfg, client_factory=_CountingClient, audit_log_path=audit_path, cap_state_path=cap_path)
    assert res["status"] == "failed"
    assert res["failure_reason"] == "daily_cap_reached"
    assert calls["n"] == 0
