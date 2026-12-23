"""CrewAI tools that wrap Aegis's shared analysis layer + detectors.

The agents can only report what these tools return, so the grounding logic is reused,
not rewritten. Data comes from the shared `analysis` layer — the SAME live Sophtron
pull (or the bundled sample when no creds) that powers the chat (Phase 3) and MCP
server (Phase 6) — so Phase 4 stays consistent with the rest of the app.
"""
from __future__ import annotations

import json

from crewai.tools import tool

from aegis import analysis
from aegis.monitor.leaks import find_leaks
from aegis.notify.notifier import notify
from aegis.rag import chroma_store
from aegis.safety import sanitize


def _ensure_index() -> None:
    """Build the Chroma index from the current window if it isn't there yet."""
    chroma_store.ensure(analysis.get_transactions(90), analysis.data_source())


@tool("Scan transactions for money leaks")
def scan_transactions() -> str:
    """Pull + categorize the user's transactions (live accounts, else sample), then run
    the leak detectors. Returns a JSON list of findings (duplicate charges, subscription
    price hikes), each with title, detail, monthly_impact, and evidence transactions."""
    findings = find_leaks(analysis.get_transactions(90))
    return json.dumps(sanitize([f.model_dump() for f in findings]), indent=2)


@tool("Query the user's transaction history")
def query_transactions(question: str) -> str:
    """Semantic search over the user's real transactions. Use this to verify or
    ground a claim before reporting it. Returns the top matching transactions."""
    _ensure_index()
    hits = chroma_store.query(question, k=5, source=analysis.data_source())
    return json.dumps(sanitize([h["meta"] for h in hits]), indent=2)


@tool("Send a notification to the user")
def send_notification(message: str) -> str:
    """Deliver the final summary to the user via console (and Pushover if set)."""
    notify("Aegis Finance Alert", message)
    return "Notification sent."
