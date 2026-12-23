"""Entry point for the Claude Desktop bundle: runs the Aegis MCP server over stdio.

The bundle ships the `aegis` package next to this folder (added by scripts/build_mcpb.py);
Claude Desktop installs the dependencies from the bundle's pyproject.toml with uv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.mcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
