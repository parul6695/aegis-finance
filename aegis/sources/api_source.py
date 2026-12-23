"""Automated pull source — removes the manual download/upload step.

Instead of a human exporting a CSV/PDF and dropping it into `private/`, an
aggregator (open-banking) API delivers already-structured, already-categorized
transactions over an OAuth link. This class is **provider-agnostic**: give it a
`fetch()` that returns the provider's transaction dicts plus a `field_map`, and it
yields Aegis `Transaction`s — reusing the same redact + normalize pipeline.

Why this is safer than files:
- No statements sit on disk (nothing to leak or accidentally commit).
- Access is a revocable, read-only token — not your banking password.
- Data flows API -> memory -> redaction, so PII never lands in a file.

The `fetch` callable is injected, so this stays free of any vendor SDK and is
trivially testable (see `demo_fetch`). Wiring a real provider is a thin adapter:
implement a `fetch()` that calls the provider's "sync transactions" endpoint.
"""
from __future__ import annotations

from typing import Callable

from aegis.models import Transaction
from aegis.observability.tracing import trace
from aegis.sources.normalize import normalize_merchant
from aegis.sources.redact import redact_text

# Default keys follow the common aggregator shape; override per provider.
_DEFAULT_FIELD_MAP = {
    "date": "date",
    "description": "name",
    "amount": "amount",
    "source_category": "category",
}


class ApiStatementSource:
    def __init__(
        self,
        fetch: Callable[[], list[dict]],
        field_map: dict | None = None,
        spend_is_positive: bool = True,
    ):
        """`spend_is_positive` normalizes provider sign conventions to spend-positive."""
        self.fetch = fetch
        self.field_map = {**_DEFAULT_FIELD_MAP, **(field_map or {})}
        self.spend_is_positive = spend_is_positive

    @trace("sources.api.load")
    def load(self) -> list[Transaction]:
        fm = self.field_map
        out: list[Transaction] = []
        for raw in self.fetch():
            try:
                amount = float(raw.get(fm["amount"], 0) or 0)
            except (TypeError, ValueError):
                continue
            if not self.spend_is_positive:
                amount = -amount
            desc = normalize_merchant(redact_text(str(raw.get(fm["description"], "")).strip()))
            if not desc:
                continue
            cat = raw.get(fm["source_category"])
            out.append(
                Transaction(
                    date=str(raw.get(fm["date"], "")).strip(),
                    description=desc,
                    amount=amount,
                    source_category=(str(cat).strip() if cat else None),
                )
            )
        return out


def demo_fetch() -> list[dict]:
    """Synthetic provider-shaped rows so the API seam runs with no credentials."""
    return [
        {"date": "2026-07-01", "name": "WHOLE FOODS MKT #10234", "amount": 54.20, "category": "Groceries"},
        {"date": "2026-07-03", "name": "NETFLIX.COM", "amount": 15.49, "category": "Services"},
        {"date": "2026-07-07", "name": "UBER EATS", "amount": 27.63, "category": "Restaurants"},
        {"date": "2026-07-20", "name": "PAYMENT - THANK YOU", "amount": -200.00, "category": "Payment"},
    ]
