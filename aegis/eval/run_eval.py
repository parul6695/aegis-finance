"""Phase 1 eval harness: categorization accuracy against a golden dataset.

This is the seam for the full trust layer. Phase 3 adds RAG groundedness and
LLM-as-judge advice scoring, and wires this into CI so every prompt/model change
is regression-tested. Exits non-zero when below threshold — CI-ready.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow `python aegis/eval/run_eval.py` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import PRIVATE_DIR  # noqa: E402
from aegis.ingestion.categorizer import categorize  # noqa: E402
from aegis.models import Transaction  # noqa: E402

# Committed synthetic set (clean, shareable) vs the private hand-labeled REAL set.
GOLDEN = Path(__file__).with_name("golden_dataset.jsonl")
PRIVATE_GOLDEN = PRIVATE_DIR / "golden_real.jsonl"
THRESHOLD = 0.9        # gate for the clean committed set
REAL_THRESHOLD = 0.7   # realistic gate for noisy real merchant strings


def default_golden() -> Path:
    """Real hand-labeled set first; fall back to the committed synthetic set.

    An empty private file (e.g. a promote with no corrections yet) counts as absent,
    otherwise accuracy would divide by zero.
    """
    if PRIVATE_GOLDEN.exists() and PRIVATE_GOLDEN.read_text().strip():
        return PRIVATE_GOLDEN
    return GOLDEN


def load_golden(path: Path | None = None) -> list[dict]:
    path = path or default_golden()
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run(golden_path: Path | None = None, threshold: float | None = None) -> float:
    golden_path = golden_path or default_golden()
    if threshold is None:
        threshold = REAL_THRESHOLD if golden_path == PRIVATE_GOLDEN else THRESHOLD
    golden = load_golden(golden_path)
    print(f"Golden set: {golden_path.name} ({'REAL' if golden_path == PRIVATE_GOLDEN else 'sample'})")
    txns = [Transaction(date="2026-01-01", description=g["description"], amount=1.0) for g in golden]
    categorize(txns)

    correct = 0
    print(f"\n{'description':<28}{'expected':<16}{'predicted':<16}{'ok'}")
    print("-" * 66)
    for g, t in zip(golden, txns):
        ok = t.category == g["expected_category"]
        correct += ok
        print(f"{g['description']:<28}{g['expected_category']:<16}{t.category:<16}{'✅' if ok else '❌'}")

    acc = correct / len(golden)
    print("-" * 66)
    print(f"Categorization accuracy: {acc:.1%} ({correct}/{len(golden)})  threshold={threshold:.0%}\n")
    return acc


if __name__ == "__main__":
    # Optional args: path to a golden .jsonl (default: real set if present, else committed)
    # and threshold (default: chosen automatically for the set).
    path = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else default_golden()
    thr = float(sys.argv[2]) if len(sys.argv) > 2 else (
        REAL_THRESHOLD if path == PRIVATE_GOLDEN else THRESHOLD
    )
    accuracy = run(path, thr)
    sys.exit(0 if accuracy >= thr else 1)
