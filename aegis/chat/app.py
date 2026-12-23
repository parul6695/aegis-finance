"""Gradio chat UI — 'Ask Aegis anything about my money'.

    uv run python scripts/run_chat.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import gradio as gr

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.chat.agent import respond  # noqa: E402

EXAMPLES = [
    "Where is most of my money going?",
    "Any duplicate charges or price hikes I should worry about?",
    "How much did I spend on restaurants?",
    "Should I pay my credit card statements now, or dispute anything first?",
    "Did I get charged by any streaming or subscription services?",
]


def build_chat() -> gr.Blocks:
    with gr.Blocks(title="Aegis — Ask about your money", fill_height=True) as demo:
        gr.Markdown(
            "# 💸 Aegis — ask anything about your money\n"
            "Answers are grounded in your real transactions via tools "
            "(semantic search, spending summary, leak detectors, balances). "
            "Aegis won't invent numbers — every figure comes from a tool call."
        )
        gr.ChatInterface(
            fn=respond,
            examples=EXAMPLES,
            chatbot=gr.Chatbot(height=460, show_label=False),
            fill_height=True,
        )
    return demo


if __name__ == "__main__":
    build_chat().launch(server_port=7860)
