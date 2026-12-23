"""Import a real card/bank statement -> redact -> normalize -> categorize -> monitor.

Issuer-agnostic: handles BOTH CSV and PDF, auto-detected by file extension. No
card/bank names or per-issuer flags — column names and sign conventions are
resolved automatically inside the source layer. When a statement carries its own
category column, those labels are used as free ground-truth to score the categorizer.

Usage:
    python scripts/run_import.py                         # bundled sample CSV
    python scripts/run_import.py private/statement.csv
    python scripts/run_import.py private/statement.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.config import SAMPLE_STATEMENT, has_openai  # noqa: E402
from aegis.ingestion.categorizer import categorize  # noqa: E402
from aegis.models import CATEGORIES  # noqa: E402
from aegis.monitor.leaks import find_leaks, summarize  # noqa: E402
from aegis.notify.notifier import notify  # noqa: E402
from aegis.sources import load_source  # noqa: E402
from aegis.sources.redact import contains_pii  # noqa: E402

# Common issuer category vocabulary -> our taxonomy, so real-data accuracy is
# meaningful regardless of which institution exported the file. These are generic
# financial-category words shared across most statements, not issuer-specific.
_ISSUER_CATEGORY_TO_OURS = {
    "supermarkets": "Groceries",
    "grocery": "Groceries",
    "groceries": "Groceries",
    "warehouse clubs": "Groceries",
    "restaurants": "Dining",
    "dining": "Dining",
    "food & drink": "Dining",
    "gasoline": "Transport",
    "gas": "Transport",
    "travel": "Transport",
    "automotive": "Transport",
    "transportation": "Transport",
    "merchandise": "Shopping",
    "shopping": "Shopping",
    "department stores": "Shopping",
    "entertainment": "Entertainment",
    "medical services": "Other",
    "services": None,  # ambiguous (subs, utilities, gym) — skip in scoring
    "payments and credits": None,  # not spending — skip
    "payment": None,
}


def _map_source_category(raw: str | None) -> str | None:
    if not raw:
        return None
    return _ISSUER_CATEGORY_TO_OURS.get(raw.strip().lower(), None)


def main() -> None:
    ap = argparse.ArgumentParser(description="Import a card/bank statement (CSV or PDF) into Aegis.")
    ap.add_argument("path", nargs="?", default=str(SAMPLE_STATEMENT))
    ap.add_argument("--no-rag", action="store_true", help="Skip building the RAG store.")
    args = ap.parse_args()

    path = Path(args.path)
    print(f"Importing {path} (format: {path.suffix.lower() or '?'}) ...")
    source = load_source(path)
    txns = source.load()
    print(f"  -> {len(txns)} transactions")

    leaked = [t for t in txns if contains_pii(t.description)]
    print(f"  PII check: {len(leaked)} descriptions still contain raw numbers (should be 0)")

    print("Categorizing ...")
    categorize(txns)

    # Real-data eval: our category vs the statement's own category (mapped), when present.
    scored = [(t, _map_source_category(t.source_category)) for t in txns]
    scored = [(t, gt) for t, gt in scored if gt in CATEGORIES]
    if scored:
        correct = sum(1 for t, gt in scored if t.category == gt)
        acc = correct / len(scored)
        print(f"\nReal-data categorizer accuracy vs statement labels: "
              f"{correct}/{len(scored)} = {acc:.0%}")
        for t, gt in scored:
            flag = "ok " if t.category == gt else "MISS"
            print(f"  [{flag}] {t.description[:32]:<32} ours={t.category:<12} label={gt}")

    if not args.no_rag and has_openai():
        from aegis.rag.store import build_store

        print("\nBuilding RAG store ...")
        build_store(txns)
    elif not args.no_rag:
        print("\nSkipping RAG store (no OPENAI_API_KEY).")

    print("\nScanning for money leaks ...")
    findings = find_leaks(txns)
    notify("Aegis import complete", summarize(findings))


if __name__ == "__main__":
    main()
