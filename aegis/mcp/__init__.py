"""Phase 6 — Model Context Protocol (MCP) layer.

`server.py` exposes Aegis's live finance data + deterministic detectors as MCP
tools; `client.py` is an MCP client that lets an LLM agent call those tools. This
is the Capstone "agents + MCP tools" pattern applied to real money data.
"""
