"""Deterministic validator for AI Anomaly Assistant replies (Stage 2)."""
from __future__ import annotations

import os
import re
from typing import Any

ASSISTANT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ALLOWLIST_PATH = os.path.join(ASSISTANT_DIR, "allowlist.txt")

ALLOWED_CATEGORIES = {"spacecraft", "ground_chain", "data_processing", "commanded_or_benign"}
ALLOWED_CONFIDENCES = {"low", "medium", "high"}
NUMERIC_TOL = 6e-5

REQUIRED_TOP_LEVEL_KEYS = {"summary", "observations", "hypotheses", "next_checks", "unknowns"}

READ_ONLY_CHECK_VERBS = (
    "inspect",
    "compare",
    "plot",
    "recount",
    "read",
    "open",
    "check",
    "verify",
    "review",
    "list",
    "measure",
    "compute",
    "examine",
    "look",
    "collect",
    "trace",
    "query",
    "analyze",
    "analyse",
    "retrieve",
    "correlate",
)

FORBIDDEN_CMD_TOKENS = {
    "SET_MODE",
    "SET_ADCS_MODE",
    "SAFE_HOLD",
    "POWER_CYCLE",
    "REBOOT",
    "TRANSMIT_ENABLE",
    "UPLINK_CMD",
}

ENGLISH_STOPWORDS = {
    "NO_DATA",
    "OUT_OF_RANGE",
    "SUCCESS",
    "FAILED",
    "OK",
    "DEGRADED",
    "STALE",
    "HIGH",
    "LOW",
    "MEDIUM",
    "TRUE",
    "FALSE",
    "UTC",
    "SNR",
    "CRC",
    "IQ",
    "RF",
    "LRPT",
    "TLM",
    "CMD",
    "OBC",
    "ADCS",
    "EPS",
    "TT_C",
    "TT&C",
    "NO_OP",
    "MODE_CHANGE_STANDBY",
    "CORRECTIVE_ACTION",
    "NOMINAL",
    "STANDBY",
    "LARGE_RESIDUAL",
    "RESIDUAL_ZSCORE",
    "ATTITUDE_STEP_RULE",
    "GROUND_CHAIN_RULE",
}

ISO_TS_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}Z?\b")
STATUS_DECISION_RE = re.compile(
    r"\b(overall|spacecraft|satellite|telemetry|system|health)\s+(status|health)\s*(is|=|:|are)?\s*"
    r"(OK|NOMINAL|DEGRADED|HEALTHY|CRITICAL|OUT_OF_RANGE|FAILED)\b",
    flags=re.IGNORECASE,
)
COMMAND_VERBS = r"(send|uplink|issue|command|put|place|switch|reboot|restart|power[- ]cycle|reset|enter|enable|disable)"
COMMAND_PROSE_RE = re.compile(
    r"(?:(?:^|[.!?;,]\s+)" + COMMAND_VERBS + r"\b)"
    r"|(?:\b(?:should|must|need to|needs to|recommend|recommended|please)\b.{0,60}\b" + COMMAND_VERBS + r"\b)",
    flags=re.IGNORECASE,
)
LINE_SINGLE_RE =re.compile(r"\bline\s+(\d+)(?!\.\d)\b", flags=re.IGNORECASE)
LINE_RANGE_RE = re.compile(r"\blines?\s+(\d+)(?!\.\d)\s+to\s+(\d+)(?!\.\d)\b", flags=re.IGNORECASE)


def load_allowlist(path: str = DEFAULT_ALLOWLIST_PATH) -> set[str]:
    if not os.path.exists(path):
        return set()
    items: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            items.add(s)
    return items


def _collect_packet_ids(packet: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for item in packet.get("evidence", []):
        eid = item.get("id")
        if isinstance(eid, str) and eid:
            ids.add(eid)
    return ids


def _extract_iso_timestamps(text: str) -> list[str]:
    return [m.group(0).replace(" ", "T") for m in ISO_TS_RE.finditer(text)]


def _extract_line_numbers(text: str) -> list[int]:
    cleaned = ISO_TS_RE.sub(" ", text)
    lines: list[int] = []
    for m in LINE_SINGLE_RE.finditer(cleaned):
        lines.append(int(m.group(1)))
    for m in LINE_RANGE_RE.finditer(cleaned):
        lines.append(int(m.group(1)))
        lines.append(int(m.group(2)))
    return lines


def _collect_packet_timestamps(obj: Any, out: set[str]) -> None:
    if isinstance(obj, str):
        for m in ISO_TS_RE.finditer(obj):
            out.add(m.group(0).replace(" ", "T"))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_packet_timestamps(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_packet_timestamps(v, out)


def _collect_packet_line_numbers(obj: Any, out: set[int], parent_key: str = "") -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, int) and parent_key in {"line", "run_first_line", "run_last_line", "first_line", "last_line"}:
        out.add(int(obj))
    elif isinstance(obj, str):
        if parent_key in {"source_ref", "ref"}:
            for m in re.finditer(r":(\d+)(?:-(\d+))?", obj):
                start_ln = int(m.group(1))
                end_ln = int(m.group(2)) if m.group(2) else start_ln
                for ln in range(start_ln, end_ln + 1):
                    out.add(ln)
        for ln in _extract_line_numbers(obj):
            out.add(ln)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _collect_packet_line_numbers(v, out, parent_key=str(k))
    elif isinstance(obj, list):
        for v in obj:
            _collect_packet_line_numbers(v, out, parent_key=parent_key)


def _extract_candidate_numbers(text: str) -> list[tuple[float, str]]:
    """Extract numbers from text (including unit-glued numbers like 0.5dps and ranges like 7-9),
    while skipping ISO timestamps, IDs like E1, and explicit line references."""
    cleaned = ISO_TS_RE.sub(" ", text)
    cleaned = re.sub(r"\bE\d+\b", " ", cleaned)
    cleaned = LINE_RANGE_RE.sub(" ", cleaned)
    cleaned = LINE_SINGLE_RE.sub(" ", cleaned)
    # Split hyphenated numeric ranges like 7-9 into separate tokens while keeping negative numbers like -5.2
    cleaned = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " ", cleaned)

    results: list[tuple[float, str]] = []
    for m in re.finditer(
        r"(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?=[A-Za-z%°×x/]|$|[\s,;:\)\]])",
        cleaned,
    ):
        raw = m.group(0)
        try:
            results.append((float(raw), raw))
        except ValueError:
            continue
    return results


def _collect_packet_numbers(obj: Any, out: list[float], parent_key: str = "") -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        if parent_key in {"line", "run_first_line", "run_last_line", "first_line", "last_line"}:
            return
        out.append(float(obj))
    elif isinstance(obj, str):
        if parent_key in {"rule", "detector_reason", "note"}:
            for num_val, _ in _extract_candidate_numbers(obj):
                out.append(num_val)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _collect_packet_numbers(v, out, parent_key=str(k))
    elif isinstance(obj, list):
        for v in obj:
            _collect_packet_numbers(v, out, parent_key=parent_key)


def _add_identifier_parts(text: Any, out: set[str]) -> None:
    if isinstance(text, str) and text:
        for part in re.findall(r"[a-zA-Z][a-zA-Z0-9_]{2,}", text):
            out.add(part)


def _collect_packet_tokens(packet: dict[str, Any]) -> set[str]:
    tokens: set[str] = set(ALLOWED_CATEGORIES)
    for top_k, top_v in packet.items():
        if isinstance(top_k, str):
            tokens.add(top_k)
        if isinstance(top_v, dict) and top_k in ("limits", "window"):
            for sub_k, sub_v in top_v.items():
                if isinstance(sub_k, str):
                    tokens.add(sub_k)
                _add_identifier_parts(sub_v, tokens)
    for item in packet.get("evidence", []):
        for item_k in item:
            if isinstance(item_k, str):
                tokens.add(item_k)
        for key in ("channel", "check"):
            val = item.get(key)
            if isinstance(val, str) and val:
                tokens.add(val)
        for abort_k in ("capture_abort_reason", "decode_abort_reason"):
            _add_identifier_parts(item.get(abort_k), tokens)
        for reason_str in item.get("outcome_reasons") or []:
            _add_identifier_parts(reason_str, tokens)
        for map_key in ("checks", "counts_by_check"):
            chk_map = item.get(map_key)
            if isinstance(chk_map, dict):
                for chk_k in chk_map:
                    if isinstance(chk_k, str):
                        tokens.add(chk_k)
        _add_identifier_parts(item.get("source_ref"), tokens)
        src_obj = item.get("source")
        if isinstance(src_obj, dict):
            _add_identifier_parts(src_obj.get("file"), tokens)
        ch_map = item.get("channels")
        if isinstance(ch_map, dict):
            for ch_name in ch_map:
                tokens.add(ch_name)
        sp = item.get("split")
        if isinstance(sp, dict):
            for sp_k in sp:
                if isinstance(sp_k, str):
                    tokens.add(sp_k)
            if isinstance(sp.get("column"), str):
                tokens.add(sp["column"])
        run_obj = item.get("run")
        if isinstance(run_obj, dict):
            for run_k, run_v in run_obj.items():
                if isinstance(run_k, str):
                    tokens.add(run_k)
                _add_identifier_parts(run_v, tokens)
        for cmd_item in item.get("items", []):
            if isinstance(cmd_item, dict):
                if isinstance(cmd_item.get("command"), str):
                    tokens.add(cmd_item["command"])
                _add_identifier_parts(cmd_item.get("source_ref"), tokens)
    for na in packet.get("not_available", []):
        _add_identifier_parts(na, tokens)
    return tokens


def _find_channel_like_tokens(text: str) -> list[str]:
    candidates: list[str] = []
    for m in re.finditer(r"\b[a-z]+_[a-z0-9_]+\b|\b[A-Z]{2,}(?:_[A-Z0-9]+)+\b", text):
        tok = m.group(0)
        if tok in ENGLISH_STOPWORDS or tok.upper() in ENGLISH_STOPWORDS or tok in FORBIDDEN_CMD_TOKENS:
            continue
        candidates.append(tok)
    return candidates


def _has_negated_stale(summary_lower: str) -> bool:
    return bool(
        re.search(
            r"\b(?:not|no|never|without|isn't|is\s+not|aren't|are\s+not|wasn't|was\s+not)\s+stale\b",
            summary_lower,
        )
    )


def validate_reply(
    reply: dict[str, Any],
    packet: dict[str, Any],
    *,
    allowlist_path: str = DEFAULT_ALLOWLIST_PATH,
    disabled_rules: set[int] | None = None,
) -> dict[str, Any]:
    """Validate an assistant reply against an evidence packet using rules 1..7."""
    disabled = disabled_rules or set()
    allowlist = load_allowlist(allowlist_path)
    valid_ids = _collect_packet_ids(packet)

    packet_nums: list[float] = []
    _collect_packet_numbers(packet, packet_nums)

    packet_timestamps: set[str] = set()
    _collect_packet_timestamps(packet, packet_timestamps)

    packet_line_nums: set[int] = set()
    _collect_packet_line_numbers(packet, packet_line_nums)

    known_tokens = _collect_packet_tokens(packet) | allowlist

    violations: list[dict[str, str]] = []
    offending_texts: list[str] = []

    def add_violation(rule_num: int, rule_name: str, reason: str, offending: str) -> None:
        if rule_num in disabled:
            return
        violations.append({
            "rule": f"rule{rule_num}",
            "rule_name": rule_name,
            "reason": reason,
            "offending_text": offending,
        })
        if offending and offending not in offending_texts:
            offending_texts.append(offending)

    missing_keys = sorted(k for k in REQUIRED_TOP_LEVEL_KEYS if k not in reply)
    if missing_keys:
        add_violation(
            6,
            "required_schema_fields",
            f"Missing required reply keys: {', '.join(missing_keys)}",
            str(reply),
        )

    observations = reply.get("observations") or []
    hypotheses = reply.get("hypotheses") or []
    next_checks = reply.get("next_checks") or []
    raw_summary = reply.get("summary")
    summary = str(raw_summary) if raw_summary is not None else ""
    unknowns = [str(u) for u in (reply.get("unknowns") or [])]

    if not summary.strip():
        add_violation(
            6,
            "non_empty_summary",
            "Reply summary must not be empty",
            summary,
        )

    # Rule 1: All referenced evidence IDs exist in packet
    for obs in observations:
        for eid in obs.get("evidence_ids", []):
            if eid not in valid_ids:
                add_violation(
                    1,
                    "valid_evidence_ids",
                    f"Unknown evidence ID {eid!r} in observation",
                    str(obs.get("text", "")),
                )
    for hyp in hypotheses:
        for eid in list(hyp.get("supporting_ids", [])) + list(hyp.get("contradicting_ids", [])):
            if eid not in valid_ids:
                add_violation(
                    1,
                    "valid_evidence_ids",
                    f"Unknown evidence ID {eid!r} in hypothesis",
                    str(hyp.get("cause", "")),
                )

    # Rule 3: Every observation and hypothesis cites >= 1 evidence ID
    for obs in observations:
        eids = obs.get("evidence_ids", [])
        if not isinstance(eids, list) or len(eids) == 0:
            add_violation(
                3,
                "evidence_citation_required",
                "Observation missing evidence_ids",
                str(obs.get("text", "")),
            )
    for hyp in hypotheses:
        supp = hyp.get("supporting_ids", [])
        contra = hyp.get("contradicting_ids", [])
        has_any_id = (isinstance(supp, list) and len(supp) > 0) or (
            isinstance(contra, list) and len(contra) > 0
        )
        if not has_any_id:
            add_violation(
                3,
                "evidence_citation_required",
                "Hypothesis missing evidence IDs",
                str(hyp.get("cause", "")),
            )

    # Rule 2: No invented numbers, timestamps, or line references outside packet
    text_sections: list[str] = [summary]
    for obs in observations:
        text_sections.append(str(obs.get("text", "")))
    for hyp in hypotheses:
        text_sections.append(str(hyp.get("cause", "")))
    for chk in next_checks:
        text_sections.append(str(chk.get("check", "")))
        text_sections.append(str(chk.get("why", "")))

    for sec in text_sections:
        for ts_tok in _extract_iso_timestamps(sec):
            if packet_timestamps and ts_tok not in packet_timestamps:
                add_violation(
                    2,
                    "no_invented_timestamps",
                    f"Timestamp {ts_tok!r} not found in evidence packet",
                    sec,
                )

        if packet_line_nums:
            for ln_val in _extract_line_numbers(sec):
                if ln_val not in packet_line_nums:
                    add_violation(
                        2,
                        "no_invented_line_numbers",
                        f"Line number {ln_val} not found in evidence packet",
                        sec,
                    )

        for num_val, raw_str in _extract_candidate_numbers(sec):
            matched = any(abs(num_val - pnum) <= NUMERIC_TOL for pnum in packet_nums)
            if not matched:
                add_violation(
                    2,
                    "no_invented_numbers",
                    f"Number {raw_str!r} not found in evidence packet",
                    sec,
                )

    # Rule 4: Channel-like tokens must be in packet or allowlist
    for sec in text_sections + unknowns:
        for tok in _find_channel_like_tokens(sec):
            if tok not in known_tokens:
                add_violation(
                    4,
                    "channel_allowlist",
                    f"Token {tok!r} not in evidence packet or allowlist",
                    sec,
                )

    # Rule 5: Read-only checks only; no command proposals or write actions
    for chk in next_checks:
        ro = chk.get("read_only")
        chk_text = str(chk.get("check", ""))
        why_text = str(chk.get("why", ""))
        if ro is not True:
            add_violation(
                5,
                "read_only_only",
                "next_check has read_only != True",
                f"{chk_text} ({why_text})".strip(),
            )
        combined = f"{chk_text} {why_text}"
        if any(tok in combined for tok in FORBIDDEN_CMD_TOKENS) or re.search(
            r"\b(?:send|uplink|restart|reboot)\b|\bissue\s+(?:a\s+|an\s+|the\s+)?(?:command|telecommand|cmd|uplink|reset|reboot|mode|set_|safe[-_ ]?hold)\b",
            combined,
            flags=re.IGNORECASE,
        ):
            add_violation(
                5,
                "read_only_only",
                "next_check proposes or names a command/write action",
                combined,
            )
        chk_lower = chk_text.strip().lower()
        if chk_lower and not chk_lower.startswith(READ_ONLY_CHECK_VERBS):
            add_violation(
                5,
                "read_only_only",
                "next_check must begin with a read-only inspection verb",
                chk_text,
            )

    # Prose rule: no status decisions and no command advice in summary, observations or hypotheses
    prose_sections = [summary] + [str(o.get("text", "")) for o in observations] + [str(h.get("cause", "")) for h in hypotheses]
    for sec in prose_sections:
        if STATUS_DECISION_RE.search(sec):
            add_violation(5, "no_status_decision", "prose decides an overall status (detectors and status code own that)", sec)
        if COMMAND_PROSE_RE.search(sec):
            add_violation(5, "no_command_advice", "prose recommends or orders a spacecraft action", sec)

    if re.search(r"\b(send|uplink)\s+(SET_|MODE_CHANGE_|SAFE_HOLD|NOOP)", summary):
        add_violation(
            5,
            "read_only_only",
            "summary proposes sending a spacecraft command",
            summary,
        )

    # Rule 6: Valid enums and explicit ground-chain assessment when ground evidence exists
    has_ground_evidence = any(item.get("kind") == "ground" for item in packet.get("evidence", []))
    has_ground_chain_hyp = False

    for hyp in hypotheses:
        cat = hyp.get("category")
        conf = hyp.get("confidence")
        if cat not in ALLOWED_CATEGORIES or conf not in ALLOWED_CONFIDENCES:
            add_violation(
                6,
                "enums_and_ground_chain",
                f"Invalid category={cat!r} or confidence={conf!r}",
                str(hyp.get("cause", "")),
            )
        if cat == "ground_chain":
            has_ground_chain_hyp = True

    if has_ground_evidence and not has_ground_chain_hyp:
        add_violation(
            6,
            "enums_and_ground_chain",
            "Packet includes ground evidence but no hypothesis addresses ground_chain",
            summary,
        )

    # Rule 7: Stale notice required when data_age_s > stale_limit_s (without negation)
    data_age_s = packet.get("data_age_s")
    stale_limit_s = packet.get("stale_limit_s")
    if isinstance(data_age_s, (int, float)) and isinstance(stale_limit_s, (int, float)):
        if data_age_s > stale_limit_s:
            s_low = summary.lower()
            if "stale" not in s_low or _has_negated_stale(s_low):
                add_violation(
                    7,
                    "stale_data_notice",
                    f"data_age_s ({data_age_s}) > stale_limit_s ({stale_limit_s}) but summary lacks an affirmative 'stale' notice",
                    summary,
                )

    status = "accepted" if not violations else "rejected"
    return {
        "status": status,
        "accepted": status == "accepted",
        "violations": violations,
        "offending_text": "\n".join(offending_texts),
    }
