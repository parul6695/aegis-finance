"""Phase 1 ingestion pipeline: load -> categorize -> build RAG store.

Uses the shared analysis layer, so it runs on your REAL linked accounts (Sophtron)
first and falls back to the bundled sample only when no credentials are configured.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis import analysis  # noqa: E402
from aegis.config import has_sophtron  # noqa: E402
from aegis.rag.store import build_store  # noqa: E402


def main() -> None:
    source = "live accounts" if has_sophtron() else "sample data"
    print(f"Loading transactions from {source} ...")
    txns = analysis.get_transactions(90)  # already categorized by the analysis layer
    print(f"  -> {len(txns)} transactions")

    by_cat: dict[str, int] = {}
    for t in txns:
        by_cat[t.category] = by_cat.get(t.category, 0) + 1
    for cat, n in sorted(by_cat.items(), key=lambda kv: -kv[1]):
        print(f"  {cat:<14}{n}")

    print("Building RAG store ...")
    build_store(txns)
    print("Done. RAG store + traces written to aegis-finance/artifacts/")


if __name__ == "__main__":
    main()
