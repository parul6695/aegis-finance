"""Launch the unified Aegis app — Chat + Observability + Review in one UI.

Pre-warms the data + vector index (so the first chat question is fast), then serves
all three interfaces as tabs at http://127.0.0.1:7870. Use this for demos; the
per-UI launchers (run_chat / run_dashboard / run_feedback) still work standalone.

    uv run python scripts/run_app.py            # local only
    uv run python scripts/run_app.py --share    # + public *.gradio.live URL
    uv run python scripts/run_app.py --demo     # bundled sample only (safe to show or record)

`--share` (or AEGIS_SHARE=1) creates a temporary public link (~72h) straight from
this machine — handy for a live demo without deploying anywhere.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# --demo must be applied before aegis is imported (config reads it at import time).
if "--demo" in sys.argv:
    os.environ["AEGIS_DEMO_SAMPLE"] = "1"

from aegis.app import CSS, THEME, build_app  # noqa: E402
from aegis.chat.agent import prewarm  # noqa: E402

if __name__ == "__main__":
    share = "--share" in sys.argv or os.getenv("AEGIS_SHARE") == "1"
    print("Warming up: pulling transactions, categorizing, building the vector index ...")
    try:
        prewarm()
        print("Ready.")
    except Exception as e:  # keep the UI up even if warmup hiccups (e.g. no network)
        print(f"Warmup skipped ({type(e).__name__}: {e}); tools will load on first use.")
    if share:
        print("Creating a public share link (temporary, ~72h) ...")
    build_app().launch(server_port=7870, theme=THEME, css=CSS, share=share)
