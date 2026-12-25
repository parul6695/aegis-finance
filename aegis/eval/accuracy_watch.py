"""Daily check that categories haven't quietly got worse.

Your corrections are kept as test cases (the private golden set). This re-scores the categorizer
on all of them and alerts once when accuracy falls more than MAX_DROP below its recent best.

It covers the built-in rules and, if enabled, the retrained model. The LLM step is left out so the
check is free, repeatable and sends nothing anywhere. Only counts are stored.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

from aegis.config import MODEL_DIR
from aegis.eval.run_eval import PRIVATE_GOLDEN, load_golden
from aegis.ingestion.categorizer import categorize
from aegis.models import Transaction
from aegis.notify.notifier import notify

HISTORY = MODEL_DIR / "accuracy_history.jsonl"
MAX_DROP = 0.05
WINDOW = 30
MIN_CASES = 10


def _history() -> list[dict]:
    try:
        return [json.loads(x) for x in HISTORY.read_text().splitlines() if x.strip()][-WINDOW:]
    except (OSError, ValueError):
        return []


def check() -> dict | None:
    """Score, record and alert. None when there are too few of the user's own labels to judge."""
    golden = load_golden(PRIVATE_GOLDEN) if PRIVATE_GOLDEN.exists() else []
    if len(golden) < MIN_CASES:
        return None
    txns = [Transaction(date="2026-01-01", description=g["description"], amount=1.0) for g in golden]
    categorize(txns, use_llm=False)
    right = sum(t.category == g["expected_category"] for t, g in zip(txns, golden))
    past = _history()
    now, best = right / len(golden), max((h["right"] / h["cases"] for h in past), default=0.0)
    dropped = now < best - MAX_DROP
    entry = {"ts": datetime.now(UTC).isoformat(), "right": right, "cases": len(golden), "dropped": dropped}
    if dropped and not (past and past[-1]["dropped"]):  # once per drop, not every day
        entry["dropped"] = notify("Aegis: categories got less accurate",
                                  f"Without AI help, right on {right} of your {len(golden)} checked transactions ({now:.0%}); "
                                  f"it was {best:.0%}. Open Review & correct to see what changed.")
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return {**entry, "best": best, "dropped": dropped}
