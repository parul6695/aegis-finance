"""Unified Aegis app — Chat, Observability, and Review in one themed, tabbed UI.

A single, demo-friendly entry point that composes the three existing Gradio UIs
into one branded app on one port (instead of chat=7860, dashboard=7862,
feedback=7861). This is a thin composition over the existing `build_*` functions,
so each UI still runs standalone for focused debugging.

    aegis-app                             # installed: uvx --from aegis-finance-mcp aegis-app
    uv run python scripts/run_app.py      # source checkout (adds --demo and --share)
"""
from __future__ import annotations

import sys
from pathlib import Path

import gradio as gr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.chat.app import build_chat  # noqa: E402
from aegis.config import SMART_MODEL, has_openai  # noqa: E402
from aegis.dashboard.app import build_dashboard  # noqa: E402
from aegis.feedback.review import build_review  # noqa: E402

# Cohesive, professional look across all tabs; the theme is applied at launch()
# (Gradio 6 moved `theme` off the Blocks constructor) and cascades to each child
# UI's re-rendered components.
THEME = gr.themes.Soft(primary_hue="indigo", secondary_hue="blue", neutral_hue="slate")

CSS = """
.gradio-container { max-width: 1180px !important; margin: 0 auto !important; }
#aegis-hero {
  background: linear-gradient(135deg, #4f46e5 0%, #2563eb 60%, #0ea5e9 100%);
  color: #fff; border-radius: 16px; padding: 22px 26px; margin-bottom: 8px;
  box-shadow: 0 8px 24px rgba(37,99,235,0.20);
}
#aegis-hero h1 { color: #fff !important; margin: 0 0 4px 0; font-size: 1.6rem; }
#aegis-hero p { color: #eef2ff !important; margin: 0; font-size: 0.98rem; }
#aegis-badges { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 8px; }
#aegis-badges .pill {
  background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.28);
  border-radius: 999px; padding: 4px 12px; font-size: 0.82rem; font-weight: 600;
}
#aegis-footer { text-align: center; color: var(--body-text-color-subdued);
  font-size: 0.82rem; margin-top: 10px; }
"""


def _badges_html() -> str:
    """Honest, at-a-glance status of the two things that change behavior: the data
    source (live cards vs bundled sample) and whether an LLM key is present."""
    from aegis.config import DEMO_SAMPLE

    from aegis.analysis import data_source

    source = "🟡 Sample data (demo mode)" if DEMO_SAMPLE else {
        "aggregator": "🟢 Linked cards", "statements": "🟢 Your statements"}.get(data_source(), "🟡 Sample data")
    llm = f"🟢 OpenAI · {SMART_MODEL}" if has_openai() else "⚪ No key (chat is off)"
    return (
        "<div id='aegis-badges'>"
        f"<span class='pill'>Data: {source}</span>"
        f"<span class='pill'>LLM: {llm}</span>"
        "<span class='pill'>Window: 90 days</span>"
        "<span class='pill'>Grounded: every $ from a tool call</span>"
        "</div>"
    )


def build_app() -> gr.Blocks:
    """Compose the three UIs into one tabbed, themed Blocks.

    Each child UI is built as its own Blocks, then re-rendered into a tab via
    `.render()` (the same mechanism `gr.TabbedInterface` uses) so the parent theme
    and layout apply uniformly.
    """
    from aegis.config import PUBLIC_DEMO
    from aegis.upload import build_upload

    chat, dashboard, review = build_chat(), build_dashboard(), build_review()
    upload = None if PUBLIC_DEMO else build_upload()  # never on a shared deployment
    with gr.Blocks(title="Aegis — private finance guardian") as app:
        gr.HTML(
            "<div id='aegis-hero'>"
            "<h1>🛡️ Aegis — a private finance guardian for the AI assistant you already use</h1>"
            "<p>Finds money leaks in your own statements, answers only from your data, and "
            "measures its own accuracy, with evaluation, observability and a feedback loop.</p>"
            f"{_badges_html()}"
            "</div>"
        )
        with gr.Tabs():
            with gr.Tab("💸 Ask Aegis"):
                chat.render()
            with gr.Tab("📊 Observability"):
                dashboard.render()
            with gr.Tab("✍️ Review & correct"):
                review.render()
            if upload is not None:
                with gr.Tab("📥 Add statements"):
                    upload.render()
        gr.HTML(
            "<div id='aegis-footer'>Aegis · CrewAI · MCP · Chroma RAG · OpenAI · "
            "scikit-learn · Gradio &nbsp;•&nbsp; packaged as <code>aegis-finance-mcp</code></div>"
        )
    return app


def main() -> int:
    """`aegis-app`: open the web app (chat, dashboard, corrections, add statements) on this computer."""
    import os

    port = int(os.getenv("AEGIS_APP_PORT") or 7870)
    print(f"Starting Aegis. When it is ready, open http://127.0.0.1:{port} (press Ctrl+C here to stop).")
    build_app().launch(server_name="127.0.0.1", server_port=port, theme=THEME, css=CSS, inbrowser=not os.getenv("CI"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
