"""Phase 4 entry point: run the CrewAI finance crew.

CrewAI runs in its OWN environment (every CrewAI release requires mcp<2, while the
Aegis package needs mcp>=2.3 for the MCP server). From inside aegis-finance:

    uv run --no-config --no-project --with-requirements crew-requirements.txt \
        python scripts/run_crew.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.crew.finance_crew import FinanceCrew  # noqa: E402


def main() -> None:
    result = FinanceCrew().crew().kickoff(inputs={})
    print("\n" + "=" * 60)
    print("FINAL CREW OUTPUT")
    print("=" * 60)
    print(result.raw)


if __name__ == "__main__":
    main()
