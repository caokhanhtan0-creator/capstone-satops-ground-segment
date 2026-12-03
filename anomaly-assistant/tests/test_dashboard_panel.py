"""Tests for Stage 5 Streamlit dashboard panel using AppTest.from_file on the real app.py."""
import json
import os
import sys
from unittest.mock import patch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSISTANT_DIR = os.path.join(ROOT, "anomaly-assistant")
APP_PATH = os.path.join(ROOT, "telemetry-dashboard", "app.py")
if ASSISTANT_DIR not in sys.path:
    sys.path.insert(0, ASSISTANT_DIR)

import client  # noqa: E402


def _select_file(at, filename: str):
    box = at.sidebar.selectbox[0]
    matches = [o for o in box.options if o.replace("\\", "/").endswith("/" + filename)]
    assert matches, f"{filename} not offered in sidebar options: {box.options}"
    box.set_value(matches[0]).run()
    assert not at.exception
    return at


def test_real_app_renders_panel_caches_accepted_and_retries_after_timeout():
    from streamlit.testing.v1 import AppTest

    with open(os.path.join(ASSISTANT_DIR, "golden/replies/good_case1.json"), encoding="utf-8") as f:
        good_reply = json.load(f)["reply"]

    calls = {"n": 0}

    def flaky_then_good_runner(pkt):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "status": "failed",
                "failure_reason": "timeout",
                "reply": None,
                "validation": None,
            }
        return {
            "status": "accepted",
            "reply": good_reply,
            "failure_reason": None,
            "validation": {"accepted": True, "violations": []},
        }

    with patch.object(client, "run_assistant", side_effect=flaky_then_good_runner):
        at = AppTest.from_file(APP_PATH, default_timeout=30).run()
        assert not at.exception
        # Real app.py renders the assistant subheader on initial load with 0 model calls
        assert any("AI Anomaly Assistant" in s.value for s in at.subheader)
        assert calls["n"] == 0

        # Select Session 19 stage1.csv -> real health_check + flag adapter builds incident & shows button
        _select_file(at, "stage1.csv")
        assert calls["n"] == 0
        assert len(at.button) == 1
        assert at.button[0].label == "Explain incident"
        assert any("State: ready" in c.value for c in at.caption)

        # First click returns timeout (F2: transport failure MUST NOT be cached)
        at.button[0].click().run()
        assert calls["n"] == 1
        assert any("timeout" in w.value for w in at.warning)
        assert any("State: model unavailable" in c.value for c in at.caption)

        # Second click retries the call and succeeds
        at.button[0].click().run()
        assert calls["n"] == 2
        assert any("AI Draft Explanation" in m.value for m in at.markdown)
        assert any("State: reply accepted" in c.value for c in at.caption)

        # Third click with same packet uses cache -> 0 additional calls
        at.button[0].click().run()
        assert calls["n"] == 2


def test_real_app_panel_states_rejected_and_no_data():
    from streamlit.testing.v1 import AppTest

    with open(os.path.join(ASSISTANT_DIR, "golden/replies/bad_rule2_invented_number.json"), encoding="utf-8") as f:
        bad_reply = json.load(f)["reply"]

    def rejecting_runner(pkt):
        return {
            "status": "rejected",
            "reply": bad_reply,
            "failure_reason": "validator_rejected",
            "validation": {"accepted": False, "violations": [{"rule": "rule2", "reason": "0.487 not in packet"}]},
        }

    with patch.object(client, "run_assistant", side_effect=rejecting_runner):
        at = AppTest.from_file(APP_PATH, default_timeout=30).run()
        assert not at.exception
        # Default telemetry.csv has unknown timestamp -> detector reports NO_DATA
        assert any("NO_DATA" in w.value for w in at.warning)
        assert any("State: NO_DATA" in c.value for c in at.caption)

        # Switch to stage1.csv and click button -> rejected reply hides raw text
        _select_file(at, "stage1.csv")
        at.button[0].click().run()
        assert any("rejected" in e.value.lower() for e in at.error)
        assert any("State: reply rejected" in c.value for c in at.caption)
        assert all("0.487" not in t.value for t in at.text)
