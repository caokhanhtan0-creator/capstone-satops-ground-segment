#!/usr/bin/env python3
"""Independent numeric grounding audit script (completely separate from validate.py).

Scans accepted assistant replies and verifies that every numeric literal in prose
fields (excluding ISO timestamps, evidence/incident IDs, and line references)
appears in the corresponding evidence packet within floating-point rounding tolerance.
"""
from __future__ import annotations

import json
import math
import re
import sys
from typing import Any

# Patterns stripped before extracting numeric values from prose
_ISO_TS_PATTERN = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}Z?\b")
_EVIDENCE_ID_PATTERN = re.compile(r"\bE\d+\b")
_INCIDENT_ID_PATTERN = re.compile(r"\bINC-[A-Z0-9_-]+\b")
_LINE_REF_PATTERN = re.compile(r"\blines?\s+\d+(?:\s*(?:to|-)\s*\d+)?\b", flags=re.IGNORECASE)

# Matches integers, decimals, negative numbers, and scientific notation even when glued to units
_NUM_TOKEN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?=[A-Za-z%°×x/]|$|[\s,;:\)\]])"
)


def collect_packet_numbers(obj: Any, out: set[float] | None = None) -> set[float]:
    """Recursively collect every numeric value (int, float, or numeric token in strings) in a packet."""
    if out is None:
        out = set()
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float)):
        if math.isfinite(float(obj)):
            out.add(float(obj))
        return out
    if isinstance(obj, str):
        cleaned = _ISO_TS_PATTERN.sub(" ", obj)
        for m in _NUM_TOKEN_PATTERN.finditer(cleaned):
            try:
                val = float(m.group(0))
                if math.isfinite(val):
                    out.add(val)
            except ValueError:
                pass
        return out
    if isinstance(obj, dict):
        for v in obj.values():
            collect_packet_numbers(v, out)
        return out
    if isinstance(obj, (list, tuple)):
        for item in obj:
            collect_packet_numbers(item, out)
        return out
    return out


def extract_prose_numbers(reply: dict[str, Any]) -> list[tuple[str, float, str]]:
    """Return list of (field_path, numeric_value, raw_token) from all prose fields of a reply."""
    fields: list[tuple[str, str]] = []
    if isinstance(reply.get("summary"), str):
        fields.append(("summary", reply["summary"]))
    for idx, obs in enumerate(reply.get("observations") or []):
        if isinstance(obs, dict) and isinstance(obs.get("text"), str):
            fields.append((f"observations[{idx}].text", obs["text"]))
    for idx, hyp in enumerate(reply.get("hypotheses") or []):
        if isinstance(hyp, dict) and isinstance(hyp.get("cause"), str):
            fields.append((f"hypotheses[{idx}].cause", hyp["cause"]))
    for idx, chk in enumerate(reply.get("next_checks") or []):
        if isinstance(chk, dict):
            if isinstance(chk.get("check"), str):
                fields.append((f"next_checks[{idx}].check", chk["check"]))
            if isinstance(chk.get("why"), str):
                fields.append((f"next_checks[{idx}].why", chk["why"]))
    for idx, unk in enumerate(reply.get("unknowns") or []):
        if isinstance(unk, str):
            fields.append((f"unknowns[{idx}]", unk))

    extracted: list[tuple[str, float, str]] = []
    for path, text in fields:
        cleaned = _ISO_TS_PATTERN.sub(" ", text)
        cleaned = _INCIDENT_ID_PATTERN.sub(" ", cleaned)
        cleaned = _EVIDENCE_ID_PATTERN.sub(" ", cleaned)
        cleaned = _LINE_REF_PATTERN.sub(" ", cleaned)
        for m in _NUM_TOKEN_PATTERN.finditer(cleaned):
            raw = m.group(0)
            try:
                val = float(raw)
                if math.isfinite(val):
                    extracted.append((path, val, raw))
            except ValueError:
                pass
    return extracted


def _number_matches_packet(val: float, packet_nums: set[float], tol: float = 6e-5) -> bool:
    for pval in packet_nums:
        if abs(val - pval) <= tol:
            return True
        # Check standard 2/3/4 decimal rounding of a packet number
        for ndigits in (2, 3, 4):
            if abs(val - round(pval, ndigits)) <= tol:
                return True
    return False


def find_invented_numbers(reply: dict[str, Any], packet: dict[str, Any]) -> list[dict[str, Any]]:
    """Return any numeric tokens in reply prose that cannot be traced to packet numbers."""
    pkt_nums = collect_packet_numbers(packet)
    unmatched: list[dict[str, Any]] = []
    for path, val, raw in extract_prose_numbers(reply):
        if not _number_matches_packet(val, pkt_nums):
            unmatched.append({"field": path, "value": val, "raw": raw})
    return unmatched


def audit_runs_file(runs_jsonl_path: str) -> dict[str, Any]:
    """Audit all accepted replies in a runs.jsonl file."""
    checked = 0
    details: list[dict[str, Any]] = []
    with open(runs_jsonl_path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("status") != "accepted" or not rec.get("reply") or not rec.get("packet"):
                continue
            checked += 1
            inv = find_invented_numbers(rec["reply"], rec["packet"])
            if inv:
                details.append({
                    "line": line_no,
                    "seed": rec.get("seed"),
                    "window_id": rec.get("window_id"),
                    "repeat": rec.get("repeat"),
                    "invented": inv,
                })
    return {
        "accepted_replies_checked": checked,
        "invented_number_count": sum(len(d["invented"]) for d in details),
        "details": details,
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python3.11 anomaly-assistant/check_invented_numbers.py <runs.jsonl>")
    report = audit_runs_file(sys.argv[1])
    print(json.dumps(report, indent=2))
    if report["invented_number_count"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
