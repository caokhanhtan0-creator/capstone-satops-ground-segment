import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from check_scope_claims import check


def test_unsourced_number_is_caught():
    assert check("- Downlink rate is 38.4 kbps.")


def test_sourced_labelled_number_passes():
    assert not check("- Downlink rate is 38.4 kbps (`placeholder`, source: `capstone/scope_notes.md`).")


def test_real_scope_document_passes():
    root = Path(__file__).resolve().parents[2]
    assert check((root / "capstone" / "CAPSTONE_SCOPE.md").read_text(encoding="utf-8")) == []
