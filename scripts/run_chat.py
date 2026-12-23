"""Launch the Aegis chat UI (Phase 3).

Pre-warms the data + vector index so the first question is fast, then serves the
Gradio chat at http://127.0.0.1:7860.

    uv run python scripts/run_chat.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.chat.agent import prewarm  # noqa: E402
from aegis.chat.app import build_chat  # noqa: E402

if __name__ == "__main__":
    print("Warming up: pulling transactions, categorizing, building the vector index ...")
    try:
        prewarm()
        print("Ready.")
    except Exception as e:  # keep the UI up even if warmup hiccups (e.g. no network)
        print(f"Warmup skipped ({type(e).__name__}: {e}); tools will load on first use.")
    build_chat().launch(server_port=7860)
