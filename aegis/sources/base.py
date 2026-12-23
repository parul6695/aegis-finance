"""The source abstraction: anything that yields Transactions.

A CSV export, a PDF statement, or an aggregator API pull all implement this, so
the entire downstream pipeline (categorize, monitor, crew, RAG, dashboard) is
source-agnostic.
"""
from __future__ import annotations

from typing import Protocol

from aegis.models import Transaction


class TransactionSource(Protocol):
    def load(self) -> list[Transaction]:
        ...
