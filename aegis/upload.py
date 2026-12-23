"""Drag-and-drop statement import for the unified app ("Add statements" tab).

Files are checked structurally (aegis/sources/discovery.py), copied into
AEGIS_STATEMENTS_DIR on this machine, and the analysis cache is reset so the next question
sees them. Disabled in public-demo mode: on a shared deployment one visitor's upload
would be visible to the next.
"""
from __future__ import annotations

from pathlib import Path

from aegis import analysis
from aegis.config import PUBLIC_DEMO, STATEMENTS_DIR
from aegis.sources.discovery import import_statements, looks_like_statement


def add_statements(paths: list[str] | None) -> str:
    """Import uploaded files; returns a short markdown report for the UI."""
    if PUBLIC_DEMO:
        return "Uploads are turned off on the public demo, which only ever shows sample data."
    files = [Path(p) for p in paths or []]
    if not files:
        return "Drop one or more CSV or PDF statements exported from your bank."
    rejected = [p.name for p in files if not looks_like_statement(p)]
    results = import_statements([p for p in files if p.name not in rejected], STATEMENTS_DIR)
    analysis.reset_cache()
    lines = []
    for r in results:
        name = Path(r["source"]).name
        lines.append(f"- **{name}**: " + ("added" if r["status"] == "imported" else "already added"))
    lines += [f"- **{n}**: not recognized as a bank statement (needs date, description and amount columns)"
              for n in rejected]
    lines.append(f"\nNow analysing: **{analysis.data_source()}** data, stored only in `{STATEMENTS_DIR}`.")
    return "\n".join(lines)


def build_upload():
    import gradio as gr

    with gr.Blocks() as ui:
        gr.Markdown(
            "### Add your statements\n"
            "Download CSV or PDF statements from your bank's website and drop them here. "
            "They are checked, copied into your local statements folder, and never uploaded "
            "anywhere. Card and account numbers are masked when they are read.\n\n"
            "Tip: set `AEGIS_IMPORT_DIRS=~/Downloads` and Aegis picks up new statements "
            "from your Downloads folder by itself."
        )
        files = gr.File(file_count="multiple", file_types=[".csv", ".pdf"], type="filepath",
                        label="Bank statements (CSV or PDF)")
        report = gr.Markdown()
        files.upload(add_statements, inputs=files, outputs=report)
    return ui
