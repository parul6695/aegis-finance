"""Launch the feedback / review UI (Phase 10).

Correct categorizations, promote them into the golden set, and retrain — closing the
learning loop. Serves at http://127.0.0.1:7861.

    uv run python scripts/run_feedback.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis import analysis  # noqa: E402
from aegis.feedback.review import build_review  # noqa: E402

if __name__ == "__main__":
    print("Warming up: pulling + categorizing transactions ...")
    try:
        analysis.get_transactions(90)
        print("Ready.")
    except Exception as e:
        print(f"Warmup skipped ({type(e).__name__}: {e}).")
    build_review().launch(server_port=7861)
