"""Run the fine-tuning bake-off (base vs fine-tuned) on the held-out test set.

    uv run python scripts/run_bakeoff.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.finetune.bakeoff import run  # noqa: E402

if __name__ == "__main__":
    run()
