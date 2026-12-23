"""Statement sources + a small factory that picks one by file type.

Everything here is issuer-agnostic: the format (CSV vs PDF) is detected by file
extension, and per-file quirks (column names, sign convention) are handled
automatically inside each source. No card/bank names appear in the code.
"""
from __future__ import annotations

from pathlib import Path

from aegis.sources.api_source import ApiStatementSource
from aegis.sources.base import TransactionSource
from aegis.sources.csv_source import CsvStatementSource
from aegis.sources.pdf_source import PdfStatementSource

__all__ = [
    "TransactionSource",
    "CsvStatementSource",
    "PdfStatementSource",
    "ApiStatementSource",
    "load_source",
]


def load_source(path: str | Path) -> TransactionSource:
    """Return the right source for a statement file, detected by extension."""
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return PdfStatementSource(path)
    if ext == ".csv":
        return CsvStatementSource(path)
    raise ValueError(f"Unsupported statement type: {ext!r} (expected .pdf or .csv)")
