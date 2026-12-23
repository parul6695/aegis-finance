"""Zero-friction statement import, fully local (no server, no aggregator account).

Users shouldn't have to curate a statements folder. Three ways in, all on this machine:

1. Auto-import (opt-in): set AEGIS_IMPORT_DIRS (e.g. ~/Downloads). Whenever Aegis loads
   data, new bank statements found there are copied into AEGIS_STATEMENTS_DIR, so
   "download from the bank, then ask your assistant" is the whole workflow.
2. `aegis-import` command: preview (default) or import (--yes) from given files/folders.
3. Drag-and-drop: the "Add statements" tab in the unified app (scripts/run_app.py).

Opt-in by design: silently scanning someone's Downloads folder would be a nasty surprise
from a privacy product. Detection is structural and local: a CSV must have mappable
date/description/amount headers AND rows that parse as dates and amounts; a PDF must
read as a statement and yield transaction lines via the local regex parser. No LLM is
ever called to decide, and file NAMES are never trusted. Files are copied (never moved or
deleted), and an identical file is imported only once (content hash).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import shutil
import time
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
MAX_AGE_DAYS = int(os.getenv("AEGIS_IMPORT_MAX_AGE_DAYS") or 400)
_DATE = re.compile(r"^\s*\d{1,4}[/.-]\d{1,2}(?:[/.-]\d{2,4})?")
_AMOUNT = re.compile(r"^\s*\(?-?\$?\s?\d[\d,]*(?:\.\d{1,2})?\)?-?\s*$")
_PDF_MARKERS = ("statement", "balance", "payment due", "account number", "closing date")

# (path, mtime, size) -> is it a statement? Re-checking a 50-file Downloads folder on every
# tool call would be wasteful, and PDF text extraction is slow.
_verdicts: dict[tuple[str, float, int], bool] = {}


def _csv_is_statement(path: Path) -> bool:
    from aegis.sources.csv_mapper import _REQUIRED, _alias_map

    try:
        with path.open(newline="", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            mapping = _alias_map(headers)
            if not all(mapping.get(k) for k in _REQUIRED):
                return False
            good = 0
            for i, row in enumerate(reader):
                if i >= 50:
                    break
                d, a = str(row.get(mapping["date"]) or ""), str(row.get(mapping["amount"]) or "")
                good += bool(_DATE.match(d) and _AMOUNT.match(a))
            return good >= 2  # headers alone aren't enough: a contacts CSV can say "Name, Date"
    except (OSError, csv.Error, UnicodeError):
        return False


def _pdf_is_statement(path: Path) -> bool:
    from aegis.sources.pdf_source import _extract_pages, _rows_via_regex

    try:
        text = "\n".join(_extract_pages(path)[:3])
    except Exception:  # noqa: BLE001 - pdfplumber raises many kinds on non-PDFs
        return False
    low = text.lower()
    return any(m in low for m in _PDF_MARKERS) and len(_rows_via_regex(text)) >= 3


def looks_like_statement(path: Path) -> bool:
    """Structural check only (no LLM, no file-name trust). Cached per (path, mtime, size)."""
    try:
        st = path.stat()
    except OSError:
        return False
    if not path.is_file() or st.st_size > MAX_BYTES or path.suffix.lower() not in (".csv", ".pdf"):
        return False
    key = (str(path), st.st_mtime, st.st_size)
    if key not in _verdicts:
        _verdicts[key] = _csv_is_statement(path) if path.suffix.lower() == ".csv" else _pdf_is_statement(path)
    return _verdicts[key]


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def candidates(dirs: list[Path]) -> list[Path]:
    """Statement-like files directly inside `dirs` (not recursive), modified recently."""
    cutoff = time.time() - MAX_AGE_DAYS * 86400
    found: list[Path] = []
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            try:
                if p.is_file() and p.stat().st_mtime >= cutoff and looks_like_statement(p):
                    found.append(p)
            except OSError:
                continue
    return found


def import_statements(sources: list[Path], dest: Path, dry_run: bool = False) -> list[dict]:
    """Copy statement files (or statements found in folders) into `dest`. Idempotent.

    Returns one record per statement: {"source", "status", "imported_as"}, where status is
    imported | would_import | already_imported. Non-statements are skipped silently.
    """
    files = [p for p in sources if p.is_file() and looks_like_statement(p)]
    files += candidates([p for p in sources if p.is_dir()])
    known = {_digest(p) for p in dest.iterdir() if p.is_file()} if dest.is_dir() else set()
    out: list[dict] = []
    for src in files:
        digest = _digest(src)
        if digest in known:
            out.append({"source": str(src), "status": "already_imported", "imported_as": None})
            continue
        target = dest / f"{src.stem}-{digest[:8]}{src.suffix.lower()}"
        if not dry_run:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            known.add(digest)
        out.append({"source": str(src), "status": "would_import" if dry_run else "imported",
                    "imported_as": target.name})
    return out


def main(argv: list[str] | None = None) -> int:
    """`aegis-import`: preview or import bank statements into Aegis's statements folder."""
    from aegis.config import IMPORT_DIRS, STATEMENTS_DIR

    ap = argparse.ArgumentParser(prog="aegis-import", description=main.__doc__)
    ap.add_argument("paths", nargs="*", type=Path,
                    help="files or folders to import from (default: AEGIS_IMPORT_DIRS, else ~/Downloads)")
    ap.add_argument("--yes", action="store_true", help="actually copy the files (default: preview only)")
    args = ap.parse_args(argv)
    sources = [p.expanduser() for p in args.paths] or IMPORT_DIRS or [Path.home() / "Downloads"]
    results = import_statements(sources, STATEMENTS_DIR, dry_run=not args.yes)
    if not results:
        print(f"No bank statements found in: {', '.join(str(s) for s in sources)}")
        return 0
    for r in results:
        print(f"  {r['status']:<17} {r['source']}" + (f"  ->  {r['imported_as']}" if r["imported_as"] else ""))
    if not args.yes and any(r["status"] == "would_import" for r in results):
        print(f"\nPreview only. Run again with --yes to copy them into {STATEMENTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
