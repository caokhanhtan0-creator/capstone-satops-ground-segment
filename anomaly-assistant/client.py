"""Anthropic model client, deterministic no-key fallback, and JSONL audit logger (Stage 4)."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

from prompt import build_prompt
from validate import validate_reply

try:
    import anthropic  # type: ignore
except ImportError:  # pragma: no cover
    anthropic = None  # type: ignore

ASSISTANT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(ASSISTANT_DIR, "config.json")
DEFAULT_SCHEMA_PATH = os.path.join(ASSISTANT_DIR, "schema.json")
DEFAULT_AUDIT_LOG_PATH = os.path.join(ASSISTANT_DIR, "logs", "assistant_audit.jsonl")
DEFAULT_CAP_STATE_PATH = os.path.join(ASSISTANT_DIR, "logs", "daily_cap_state.json")

DEFAULT_MODEL_ID = "claude-haiku-4-5-20251001"
DEFAULT_TIMEOUT_S = 30.0
DEFAULT_MAX_TOKENS = 2048
DEFAULT_DAILY_CAP = 10


def load_config(path: str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not os.path.exists(path):
        return {
            "model_id": DEFAULT_MODEL_ID,
            "timeout_s": DEFAULT_TIMEOUT_S,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "daily_call_cap": DEFAULT_DAILY_CAP,
        }
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_schema(path: str = DEFAULT_SCHEMA_PATH) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def compute_packet_hash(packet: dict[str, Any]) -> str:
    canonical = json.dumps(packet, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _utc_day_str(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _utc_now_iso(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_daily_count(cap_path: str, day_str: str) -> int:
    if not os.path.exists(cap_path):
        return 0
    with open(cap_path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("day") == day_str:
        return int(data.get("count", 0))
    return 0


def _write_daily_count(cap_path: str, day_str: str, count: int) -> None:
    os.makedirs(os.path.dirname(cap_path), exist_ok=True)
    tmp_path = f"{cap_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump({"day": day_str, "count": int(count)}, f)
    os.replace(tmp_path, cap_path)


def append_audit_log(record: dict[str, Any], audit_path: str = DEFAULT_AUDIT_LOG_PATH) -> None:
    os.makedirs(os.path.dirname(audit_path), exist_ok=True)
    with open(audit_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_no_key_fallback(packet: dict[str, Any]) -> dict[str, Any]:
    """Deterministic template summary built purely from packet fields; passes validate_reply."""
    ev_list = packet.get("evidence", [])
    eids = [str(e.get("id")) for e in ev_list if e.get("id")]
    primary_eid = eids[0] if eids else "E1"

    is_stale = False
    age = packet.get("data_age_s")
    limit_s = packet.get("stale_limit_s")
    if isinstance(age, (int, float)) and isinstance(limit_s, (int, float)) and age > limit_s:
        is_stale = True

    has_ground = any(e.get("kind") == "ground" for e in ev_list)
    first_flag = next((e for e in ev_list if e.get("kind") == "flag"), None)
    primary_ev = first_flag or (ev_list[0] if ev_list else None)
    check_name = str(primary_ev.get("check")) if (primary_ev and primary_ev.get("check")) else "incident evidence"
    chan_name = str(primary_ev.get("channel")) if (primary_ev and primary_ev.get("channel")) else "telemetry"

    summary_parts = [
        f"Deterministic fallback summary for {check_name} on {chan_name}."
    ]
    if is_stale:
        summary_parts.append("Telemetry data is stale relative to the configured freshness limit.")
    if has_ground:
        summary_parts.append("Ground-link evidence is present in the packet and evaluated for ground-chain impact.")

    observations = [
        {
            "text": f"Detector evidence recorded for {check_name} on {chan_name}.",
            "evidence_ids": [primary_eid],
        }
    ]
    if has_ground:
        ground_eid = next((str(e.get("id")) for e in ev_list if e.get("kind") == "ground"), primary_eid)
        observations.append({
            "text": "Ground-link channel summary is included in the evidence packet.",
            "evidence_ids": [ground_eid],
        })

    hypotheses: list[dict[str, Any]] = []
    if has_ground:
        ground_eid = next((str(e.get("id")) for e in ev_list if e.get("kind") == "ground"), primary_eid)
        hypotheses.append({
            "cause": "Potential ground-chain link condition based on packet ground telemetry.",
            "category": "ground_chain",
            "confidence": "low",
            "supporting_ids": [ground_eid],
            "contradicting_ids": [],
        })
    hypotheses.append({
        "cause": "Candidate spacecraft or onboard condition requiring operator review.",
        "category": "spacecraft",
        "confidence": "low",
        "supporting_ids": [primary_eid],
        "contradicting_ids": [],
    })

    next_checks = [
        {
            "check": "Inspect raw telemetry rows and detector logs for the incident window.",
            "why": "Verifies channel behaviour and detector thresholds using read-only inspection.",
            "read_only": True,
        }
    ]

    unknowns = [
        "No-key deterministic fallback mode active; model explanation was not requested or key is absent.",
    ]
    for na in packet.get("not_available", []):
        unknowns.append(f"Unavailable in packet: {na}")

    return {
        "summary": " ".join(summary_parts),
        "observations": observations,
        "hypotheses": hypotheses,
        "next_checks": next_checks,
        "unknowns": unknowns,
    }


def _extract_reply_text(response: Any) -> tuple[str | None, str | None]:
    stop_reason = getattr(response, "stop_reason", None)
    if stop_reason == "refusal":
        return None, "refusal"
    if stop_reason == "max_tokens":
        return None, "max_tokens"

    content = getattr(response, "content", None) or []
    text_parts: list[str] = []
    for block in content:
        btype = getattr(block, "type", None) if not isinstance(block, dict) else block.get("type")
        if btype == "text":
            txt = getattr(block, "text", None) if not isinstance(block, dict) else block.get("text")
            if isinstance(txt, str):
                text_parts.append(txt)
    if not text_parts:
        return None, "invalid_json"
    return "".join(text_parts), None


def _extract_status_code(exc: Exception) -> int | None:
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code
    resp = getattr(exc, "response", None)
    rc = getattr(resp, "status_code", None) if resp is not None else None
    return rc if isinstance(rc, int) else None


def run_assistant(
    packet: dict[str, Any],
    *,
    config: dict[str, Any] | None = None,
    config_path: str = DEFAULT_CONFIG_PATH,
    client_factory: Any = None,
    audit_log_path: str = DEFAULT_AUDIT_LOG_PATH,
    cap_state_path: str = DEFAULT_CAP_STATE_PATH,
    schema_path: str = DEFAULT_SCHEMA_PATH,
    allow_fallback_without_key: bool = True,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Run one assistant turn with strict error handling, daily cap, validation, and audit logging."""
    cfg = load_config(config_path)
    if config:
        cfg.update(config)

    model_id = str(cfg.get("model_id", DEFAULT_MODEL_ID))
    timeout_s = float(cfg.get("timeout_s", DEFAULT_TIMEOUT_S))
    max_tokens = int(cfg.get("max_tokens", DEFAULT_MAX_TOKENS))
    effort = cfg.get("effort")
    daily_cap = int(cfg.get("daily_call_cap", DEFAULT_DAILY_CAP))

    built_prompt = build_prompt(packet)
    packet_hash = compute_packet_hash(packet)
    incident_id = str(packet.get("incident_id", "UNKNOWN"))
    day_str = _utc_day_str(now_utc)
    ts_iso = _utc_now_iso(now_utc)

    def finish(
        *,
        status: str,
        reply: dict[str, Any] | None,
        failure_reason: str | None,
        validation: dict[str, Any] | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        request_id: str | None = None,
        message_id: str | None = None,
        status_code: int | None = None,
        raw_reply: str | None = None,
        fallback_used: bool = False,
    ) -> dict[str, Any]:
        audit_rec: dict[str, Any] = {
            "timestamp_utc": ts_iso,
            "incident_id": incident_id,
            "packet_hash": packet_hash,
            "prompt_version": built_prompt["system_version"],
            "prompt_sha256": built_prompt["system_sha256"],
            "model_id": model_id,
            "status": status,
            "fallback_used": fallback_used,
            "validator_status": validation["status"] if validation else None,
            "violations": validation["violations"] if validation else [],
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "request_id": request_id,
            "message_id": message_id,
            "status_code": status_code,
            "failure_reason": failure_reason,
        }
        if raw_reply is not None:
            audit_rec["raw_reply"] = raw_reply
        append_audit_log(audit_rec, audit_path=audit_log_path)
        return {
            "status": status,
            "reply": reply,
            "failure_reason": failure_reason,
            "validation": validation,
            "fallback_used": fallback_used,
            "request_id": request_id,
            "message_id": message_id,
            "status_code": status_code,
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            },
        }

    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        if allow_fallback_without_key:
            fb_reply = build_no_key_fallback(packet)
            v = validate_reply(fb_reply, packet)
            return finish(
                status="fallback_accepted" if v["accepted"] else "fallback_rejected",
                reply=fb_reply if v["accepted"] else None,
                failure_reason="missing_key",
                validation=v,
                fallback_used=True,
            )
        return finish(status="failed", reply=None, failure_reason="missing_key")

    current_count = _read_daily_count(cap_state_path, day_str)
    if current_count >= daily_cap:
        return finish(status="failed", reply=None, failure_reason="daily_cap_reached")

    if client_factory is not None:
        sdk_client = client_factory(api_key=api_key, timeout=timeout_s)
    elif anthropic is not None:
        sdk_client = anthropic.Anthropic(api_key=api_key, timeout=timeout_s)
    else:
        return finish(status="failed", reply=None, failure_reason="api_error")

    schema = load_schema(schema_path)
    req_kwargs: dict[str, Any] = {
        "model": model_id,
        "max_tokens": max_tokens,
        "system": built_prompt["system_prompt"],
        "messages": [{"role": "user", "content": built_prompt["user_message"]}],
        "output_config": {
            "format": {
                "type": "json_schema",
                "schema": schema,
            }
        },
    }
    if effort is not None:
        req_kwargs["output_config"]["effort"] = effort

    rate_limit_cls = getattr(anthropic, "RateLimitError", None) if anthropic else None
    conn_err_cls = getattr(anthropic, "APIConnectionError", None) if anthropic else None
    timeout_err_cls = getattr(anthropic, "APITimeoutError", None) if anthropic else None
    api_status_cls = getattr(anthropic, "APIStatusError", None) if anthropic else None

    try:
        response = sdk_client.messages.create(**req_kwargs)
    except Exception as exc:  # noqa: BLE001
        if rate_limit_cls is not None and isinstance(exc, rate_limit_cls):
            reason = "rate_limit"
        elif timeout_err_cls is not None and isinstance(exc, timeout_err_cls):
            reason = "timeout"
        elif conn_err_cls is not None and isinstance(exc, conn_err_cls):
            reason = "connection_error"
        elif api_status_cls is not None and isinstance(exc, api_status_cls):
            reason = "api_error"
        else:
            raise
        _write_daily_count(cap_state_path, day_str, current_count + 1)
        return finish(
            status="failed",
            reply=None,
            failure_reason=reason,
            request_id=getattr(exc, "request_id", None),
            status_code=_extract_status_code(exc),
        )

    _write_daily_count(cap_state_path, day_str, current_count + 1)

    request_id = getattr(response, "_request_id", None) or getattr(response, "request_id", None)
    message_id = getattr(response, "id", None)
    usage_obj = getattr(response, "usage", None)
    in_tok = getattr(usage_obj, "input_tokens", None) if usage_obj else None
    out_tok = getattr(usage_obj, "output_tokens", None) if usage_obj else None

    raw_text, stop_err = _extract_reply_text(response)
    if stop_err is not None:
        return finish(
            status="failed",
            reply=None,
            failure_reason=stop_err,
            input_tokens=in_tok,
            output_tokens=out_tok,
            request_id=request_id,
            message_id=message_id,
            raw_reply=raw_text,
        )

    try:
        parsed_reply = json.loads(raw_text or "")
    except json.JSONDecodeError:
        return finish(
            status="failed",
            reply=None,
            failure_reason="invalid_json",
            input_tokens=in_tok,
            output_tokens=out_tok,
            request_id=request_id,
            message_id=message_id,
            raw_reply=raw_text,
        )

    validation = validate_reply(parsed_reply, packet)
    return finish(
        status="accepted" if validation["accepted"] else "rejected",
        reply=parsed_reply if validation["accepted"] else None,
        failure_reason=None if validation["accepted"] else "validator_rejected",
        validation=validation,
        input_tokens=in_tok,
        output_tokens=out_tok,
        request_id=request_id,
        message_id=message_id,
        raw_reply=raw_text if not validation["accepted"] else None,
    )
