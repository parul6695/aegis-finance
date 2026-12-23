"""Pydantic domain models shared across Aegis."""
from __future__ import annotations

from pydantic import BaseModel, Field

CATEGORIES = [
    "Groceries",
    "Dining",
    "Subscription",
    "Transport",
    "Travel",
    "Entertainment",
    "Fitness",
    "Shopping",
    "Utilities",
    # Added in 0.3.0 after a live test: medical bills, bank fees and paid services were
    # landing in "Other" (half of real spending in one 90-day window).
    "Health",
    "Fees",
    "Personal Services",
    "Other",
]


class Transaction(BaseModel):
    date: str
    description: str
    amount: float
    category: str | None = None
    # The statement's own category, when the export provides one. Used as free
    # ground-truth to evaluate our categorizer on real data — never overwritten.
    source_category: str | None = None


class StatementSummary(BaseModel):
    """Per-account snapshot for the 'analyze before you pay' view."""

    account_id: str
    name: str
    type: str = ""
    balance: float | None = None
    due_date: str | None = None
    spend_total: float = 0.0
    txn_count: int = 0


class Finding(BaseModel):
    """A money-leak or opportunity surfaced by the monitor."""

    kind: str = Field(description="duplicate_charge | price_hike | unused_subscription | insight")
    title: str
    detail: str
    monthly_impact: float = Field(default=0.0, description="Estimated $ impact per month")
    evidence: list[str] = Field(default_factory=list, description="Source transactions grounding this finding")
