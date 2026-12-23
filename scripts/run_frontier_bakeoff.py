"""Run the frontier model bake-off on the categorizer task.

Compares the OpenAI models listed in aegis/eval/frontier_bakeoff.py (MODELS) on the
same golden set — accuracy vs latency vs cost. Uses your OPENAI_API_KEY.

    uv run python scripts/run_frontier_bakeoff.py                       # committed golden set
    uv run python scripts/run_frontier_bakeoff.py private/golden_real.jsonl
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.eval.frontier_bakeoff import GOLDEN, run  # noqa: E402

if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else GOLDEN
    run(path)
