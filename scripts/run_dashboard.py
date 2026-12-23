"""Launch the Aegis observability dashboard.

Serves at http://127.0.0.1:7862 (chat=7860, feedback=7861), so all three UIs can
run at once without port collisions.

    uv run python scripts/run_dashboard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.dashboard.app import build_dashboard  # noqa: E402

if __name__ == "__main__":
    build_dashboard().launch(server_port=7862)
