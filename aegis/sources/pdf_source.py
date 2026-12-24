"""PDF statement ingestion — issuer-agnostic.

Some issuers only export PDFs, not CSVs. This is the "meeting-minutes-from-audio"
pattern applied to statements: take an unstructured document and turn it into
structured `Transaction` records.

Pipeline per page:
  extract text (pdfplumber) -> redact PII -> LLM structures it into JSON -> normalize.

PII is redacted BEFORE the text is sent to any LLM. If no API key is set, a
regex fallback handles the common "MM/DD  DESCRIPTION  1,234.56" line format so
the pipeline still runs offline (lower recall, but no network needed).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from aegis.llm import chat_completion, json_schema_format
from aegis.config import CHEAP_MODEL, get_client
from aegis.models import Transaction
from aegis.observability.cost import log_llm_call
from aegis.observability.tracing import trace
from aegis.sources.normalize import normalize_merchant
from aegis.sources.redact import redact_text

# "07/03  AMAZON.COM*XYZ  1,234.56"  (amount may be negative or trailing '-')
_LINE_RE = re.compile(
    r"(?P<date>\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+"
    r"(?P<desc>.+?)\s+"
    r"(?P<amount>-?\$?\d[\d,]*\.\d{2}-?)\s*$"
)


def _extract_pages(path: Path) -> list[str]:
    import pdfplumber

    pages: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return pages


def _parse_amount(raw: str) -> float:
    s = raw.strip().replace("$", "").replace(",", "")
    trailing_neg = s.endswith("-")
    s = s.strip("-")
    if not s:
        return 0.0
    val = float(s)
    return -val if trailing_neg else val


TRANSACTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "transactions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": "string"},
                    "description": {"type": "string"},
                    "amount": {"type": "number"},
                },
                "required": ["date", "description", "amount"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["transactions"],
    "additionalProperties": False,
}


def _rows_via_llm(client, text: str) -> list[dict]:
    resp = chat_completion(client, 
        model=CHEAP_MODEL,
        temperature=0,
        response_format=json_schema_format("statement_transactions", TRANSACTIONS_SCHEMA),
        messages=[
            {
                "role": "system",
                "content": (
                    "You extract transactions from one page of a credit-card statement. "
                    "Return JSON {\"transactions\": [{\"date\": str, \"description\": str, "
                    "\"amount\": number}]}. Rules: amount is POSITIVE for purchases/charges "
                    "and NEGATIVE for payments/credits/refunds. Include every purchase line. "
                    "IGNORE summary rows (previous balance, totals, interest charged, "
                    "minimum payment, fees summaries). Use the date shown (MM/DD or MM/DD/YYYY)."
                ),
            },
            {"role": "user", "content": text},
        ],
    )
    log_llm_call("sources.pdf.extract", CHEAP_MODEL, resp.usage)
    try:
        return json.loads(resp.choices[0].message.content).get("transactions", [])
    except (json.JSONDecodeError, AttributeError):
        return []


def _rows_via_regex(text: str) -> list[dict]:
    rows: list[dict] = []
    for line in text.splitlines():
        m = _LINE_RE.search(line.strip())
        if not m:
            continue
        rows.append(
            {
                "date": m.group("date"),
                "description": m.group("desc"),
                "amount": _parse_amount(m.group("amount")),
            }
        )
    return rows


class PdfStatementSource:
    """Generic PDF statement source. Works for any issuer's PDF export."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    @trace("sources.pdf.load")
    def load(self) -> list[Transaction]:
        client = get_client()
        out: list[Transaction] = []
        for page_text in _extract_pages(self.path):
            if not page_text.strip():
                continue
            safe = redact_text(page_text)  # redact BEFORE the LLM sees it
            try:
                rows = _rows_via_llm(client, safe) if client is not None else _rows_via_regex(safe)
            except Exception:  # noqa: BLE001 - bad key or offline: use the local parser instead
                client = None
                rows = _rows_via_regex(safe)
            for r in rows:
                try:
                    amount = float(r["amount"])
                except (KeyError, TypeError, ValueError):
                    continue
                desc = normalize_merchant(str(r.get("description", "")).strip())
                if not desc:
                    continue
                out.append(
                    Transaction(
                        date=str(r.get("date", "")).strip(),
                        description=desc,
                        amount=amount,
                        source_category=None,  # PDFs rarely carry the issuer's category
                    )
                )
        return out
