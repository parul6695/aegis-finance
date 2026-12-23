"""Feedback storage + promotion into the golden set.

Everything here writes to `private/` (git-ignored) — corrections are derived from real
transactions. `feedback.jsonl` is the raw signal; `golden_real.jsonl` is the curated,
human-verified truth used for eval and (via retrain) for training.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from aegis.config import PRIVATE_DIR
from aegis.models import CATEGORIES

PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
FEEDBACK_FILE = PRIVATE_DIR / "feedback.jsonl"
GOLDEN_REAL = PRIVATE_DIR / "golden_real.jsonl"


def record(description: str, predicted: str, corrected: str) -> bool:
    """Append one correction. Returns False if the corrected label is invalid."""
    if corrected not in CATEGORIES:
        return False
    desc = (description or "").strip()
    if not desc:
        return False
    row = {
        "description": desc,
        "predicted": predicted,
        "corrected": corrected,
        "ts": datetime.now(UTC).isoformat(),
    }
    with open(FEEDBACK_FILE, "a") as f:
        f.write(json.dumps(row) + "\n")
    return True


def read_feedback() -> list[dict]:
    if not FEEDBACK_FILE.exists():
        return []
    return [json.loads(line) for line in FEEDBACK_FILE.read_text().splitlines() if line.strip()]


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def corrected_pairs() -> list[tuple[str, str]]:
    """Latest correction per description (description, corrected_category)."""
    latest: dict[str, str] = {}
    for r in read_feedback():
        if r.get("corrected") in CATEGORIES:
            latest[r["description"]] = r["corrected"]
    return list(latest.items())


def promote_to_golden() -> dict:
    """Fold corrections into golden_real.jsonl (corrected label wins; dedupe by description)."""
    golden = {r["description"]: r["expected_category"] for r in _read_jsonl(GOLDEN_REAL)}
    added, updated = 0, 0
    for desc, cat in corrected_pairs():
        if desc not in golden:
            added += 1
        elif golden[desc] != cat:
            updated += 1
        golden[desc] = cat
    if not golden:  # nothing to promote yet: don't leave an empty golden set behind
        return {"golden_size": 0, "added": 0, "updated": 0}
    with open(GOLDEN_REAL, "w") as f:
        for desc, cat in golden.items():
            f.write(json.dumps({"description": desc, "expected_category": cat}) + "\n")
    return {"golden_size": len(golden), "added": added, "updated": updated}
