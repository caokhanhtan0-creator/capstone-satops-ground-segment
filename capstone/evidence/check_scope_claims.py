"""REQ-T3 / REQ-O3 checker (instructor round 1).

Unlike a grep dump, this exits 1 when a rule is broken.

REQ-O3: every table row or bullet in CAPSTONE_SCOPE.md that states a quantity
(number followed by a unit) must name a repository file/command or 'source:'.
REQ-T3: every such line that states a telemetry/link/buffer/age number must also say 'placeholder', 'simulated', 'computed'
or 'verified' (so a number is never presented without a status).

Usage: python capstone/evidence/check_scope_claims.py [path-to-md]
"""
import re
import sys
from pathlib import Path

QTY = re.compile(r"\d[\d.,]*\s*(km|kbps|bps|MB|GB|min|deg|h\b|hours|s\b|V\b|A\b|MHz|dB|images|passes|%)", re.I)
SOURCE = re.compile(r"(source:|\.py|\.md|\.txt|\.csv|\.json|python3?\S*\s|pytest|`[A-Za-z0-9_./-]+/[A-Za-z0-9_./-]+`)")
LINKQTY = re.compile(r"\d[\d.,]*\s*(kbps|bps|MB|GB|V|A|images|hours|h|%)", re.I)
STATUS = re.compile(r"(placeholder|simulated|computed|verified|real)", re.I)


def check(text):
    problems = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#") or not line.strip() or set(line.strip()) <= set("|-: "):
            continue
        if not QTY.search(line):
            continue
        if not SOURCE.search(line):
            problems.append((n, "REQ-O3 no source", line[:100]))
        if LINKQTY.search(line) and not STATUS.search(line):
            problems.append((n, "REQ-T3 no status label", line[:100]))
    return problems


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "capstone/CAPSTONE_SCOPE.md")
    probs = check(path.read_text(encoding="utf-8"))
    for p in probs:
        print("FAIL line %d: %s: %s" % p)
    print("%d problem(s) in %s" % (len(probs), path))
    sys.exit(1 if probs else 0)
