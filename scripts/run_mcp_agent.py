"""Phase 6 demo: ask the Aegis MCP agent a question about your money.

The agent connects to the Aegis MCP server (stdio), discovers its tools, and calls
them autonomously to answer — grounding every number in real tool output.

Usage:
    python scripts/run_mcp_agent.py
    python scripts/run_mcp_agent.py "Should I pay my Rewards Card statement now?"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.mcp.client import ask  # noqa: E402

DEFAULT_Q = "Should I pay my credit card statements now, or is there anything I should dispute first?"


def main() -> None:
    question = " ".join(sys.argv[1:]).strip() or DEFAULT_Q
    print(f"Q: {question}\n")
    answer = ask(question)
    print("\n" + "=" * 60)
    print("AEGIS")
    print("=" * 60)
    print(answer)


if __name__ == "__main__":
    main()
