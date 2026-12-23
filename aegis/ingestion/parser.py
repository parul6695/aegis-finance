"""Parse statements into structured Transaction records.

Phase 1 supports CSV. Phase 2 adds multi-modal PDF/receipt parsing (the
"meeting-minutes-from-audio" pattern, applied to statements).
"""
from __future__ import annotations

# TL;DR
# from __future__ import annotations
# tells Python to store type hints as plain strings until 
# something explicitly asks for the real types.
#  This eliminates forward‑reference headaches, 
#  speeds up module import, and aligns your code with 
#  the default behavior that will land in Python 3.11.

import csv
from pathlib import Path

from aegis.models import Transaction
from aegis.observability.tracing import trace


@trace("ingestion.parse_csv")
def parse_csv(path: str | Path) -> list[Transaction]:
    path = Path(path)
    rows: list[Transaction] = []
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            rows.append(
                Transaction(
                    date=row["date"].strip(),
                    description=row["description"].strip(),
                    amount=float(row["amount"]),
                )
            )
    return rows
