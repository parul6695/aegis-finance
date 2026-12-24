"""Generic CSV statement source — issuer-agnostic.

Works for any card/bank CSV export. Column names are resolved by the mapper, and
the sign convention (do purchases come through positive or negative?) is
auto-detected, so there is nothing issuer-specific in here.

Pipeline per row: map columns -> parse amount -> redact PII -> normalize merchant.
Then a second pass orients signs so that *spending is positive*.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from aegis.models import Transaction
from aegis.observability.tracing import trace
from aegis.sources.csv_mapper import map_columns
from aegis.sources.normalize import normalize_merchant
from aegis.sources.redact import redact_text

_MONEY = re.compile(r"[^0-9.\-()]")

# Words that mark a row as a credit (payment/refund), not spending. Used only to
# decide the file's sign convention — never to drop rows.
_CREDIT_HINTS = (
    "payment", "autopay", "auto pay", "thank you", "credit", "refund",
    "reversal", "returned", "cashback", "cash back", "statement credit",
)


def _parse_amount(raw: str) -> float:
    s = raw.strip()
    negative = s.startswith("(") and s.endswith(")")
    s = _MONEY.sub("", s).replace("(", "").replace(")", "")
    if not s:
        return 0.0
    val = float(s)
    return -val if negative else val


def _looks_like_credit(desc: str) -> bool:
    d = desc.lower()
    return any(h in d for h in _CREDIT_HINTS)


def _should_flip(parsed: list[tuple[str, float]]) -> bool:
    """Decide if signs must flip so spending is positive.

    Heuristic: look at non-credit (purchase) rows only. If most of them are
    negative, the file uses "purchases negative", so we flip everything.
    """
    purchases = [amt for desc, amt in parsed if not _looks_like_credit(desc) and amt != 0]
    if not purchases:
        return False
    neg = sum(1 for a in purchases if a < 0)
    return neg > len(purchases) / 2


class CsvStatementSource:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    @trace("sources.csv.load")
    def load(self) -> list[Transaction]:
        raw = self.path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:  # many banks still export Windows-encoded files
            text = raw.decode("cp1252", errors="replace")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        rows = list(reader)
        headers = reader.fieldnames or []

        mapping = map_columns(headers, rows)
        missing = [f for f in ("date", "description", "amount") if not mapping.get(f)]
        if missing:
            raise ValueError(
                f"Could not map required column(s) {missing} from headers {headers}. "
                "Check the file has date/description/amount-like columns."
            )

        # First pass: parse everything so we can auto-detect the sign convention.
        parsed: list[tuple[str, str, float, str | None]] = []
        for row in rows:
            desc_raw = str(row[mapping["description"]]).strip()
            desc = normalize_merchant(redact_text(desc_raw))
            src_cat_col = mapping.get("source_category")
            parsed.append((
                str(row[mapping["date"]]).strip(),
                desc,
                _parse_amount(str(row[mapping["amount"]])),
                (str(row[src_cat_col]).strip() if src_cat_col else None),
            ))

        flip = _should_flip([(desc, amt) for _, desc, amt, _ in parsed])
        return [
            Transaction(
                date=date,
                description=desc,
                amount=(-amt if flip else amt),
                source_category=src_cat,
            )
            for date, desc, amt, src_cat in parsed
        ]
