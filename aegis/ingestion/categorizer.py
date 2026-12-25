"""Categorize transactions.

Strategy: fast rule-based first pass, LLM fallback for the unknowns. This is the
exact seam where a *fine-tuned small model* slots in later (Phase 5) to beat the
frontier model on this narrow task — a great eval story.
"""
from __future__ import annotations

import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor

from aegis.llm import chat_completion, json_schema_format
from aegis.config import ARTIFACTS_DIR, CHEAP_MODEL, get_client
from aegis.models import CATEGORIES, Transaction
from aegis.observability.cost import log_llm_call
from aegis.observability.tracing import trace

log = logging.getLogger(__name__)

# Keyword -> category. Cheap, deterministic, and easy to unit-test.
_RULES: dict[str, str] = {
    "whole foods": "Groceries",
    "trader joe": "Groceries",
    # Warehouse clubs and supermarket chains count as Groceries (decided 2026-12-16): banks
    # often label them "Shopping", and rules run before the bank's label.
    "costco": "Groceries",
    "sam's club": "Groceries",
    "sams club": "Groceries",
    "bj's wholesale": "Groceries",
    "safeway": "Groceries",
    "kroger": "Groceries",
    "albertsons": "Groceries",
    "fred meyer": "Groceries",
    "qfc": "Groceries",
    "publix": "Groceries",
    "wegmans": "Groceries",
    "aldi": "Groceries",
    "sprouts": "Groceries",
    "h-e-b": "Groceries",
    "uber eats": "Dining",
    "netflix": "Subscription",
    "hulu": "Subscription",
    "spotify": "Subscription",
    "amazon prime": "Subscription",
    "cloudstore": "Subscription",
    "shell": "Transport",
    "amc": "Entertainment",
    "planet fitness": "Fitness",
    # Travel: lodging, flights, and booking platforms (distinct from local Transport).
    "amtrak": "Travel",
    "booking.com": "Travel",
    "airbnb": "Travel",
    "marriott": "Travel",
    "hilton": "Travel",
    "hotel": "Travel",
    "inn": "Travel",
    "airlines": "Travel",
    "air lines": "Travel",
    "delta air": "Travel",
    "united air": "Travel",
    "foreign transaction fee": "Fees",
    "interest charge": "Fees",
    "annual fee": "Fees",
    "late fee": "Fees",
    "pharmacy": "Health",
    "walgreens": "Health",
    "medical": "Health",
    "medicine": "Health",
    "dental": "Health",
    "clinic": "Health",
    "hospital": "Health",
    "coaching": "Personal Services",
    "salon": "Personal Services",
    "barber": "Personal Services",
    "tutoring": "Personal Services",
}

# The bank's / aggregator's own category label, when the data carries one. Free and usually
# right, so it is used before any model. Only unambiguous labels map; vague ones ("services",
# "personal") fall through to the model.
_SOURCE_MAP: dict[str, str] = {
    "food & drink": "Dining", "restaurants": "Dining", "dining": "Dining",
    "groceries": "Groceries", "supermarkets": "Groceries", "grocery": "Groceries",
    "gas": "Transport", "gasoline": "Transport", "automotive": "Transport",
    "shopping": "Shopping", "merchandise": "Shopping",
    "entertainment": "Entertainment",
    "bills & utilities": "Utilities", "utilities": "Utilities",
    "travel": "Travel",
    "health & wellness": "Health", "health": "Health", "medical": "Health",
    "fees & adjustments": "Fees", "fees": "Fees", "bank fees": "Fees",
}


def source_category(label: str | None) -> str | None:
    return _SOURCE_MAP.get((label or "").strip().lower())


# Short keys are matched as whole words: a bare substring check let "inn" hit
# "WINN-DIXIE"/"DINNER" (-> Travel) and "shell" hit "SHELLFISH SHACK" (-> Transport).
# Longer keys only need a word boundary at the start, so "trader joe" still matches
# "TRADER JOES" and "cloudstore" matches "CLOUDSTORE.COM".
_WHOLE_WORD = {"inn", "amc", "shell", "hotel", "hulu", "hospital", "clinic", "qfc", "aldi"}  # not HOSPITALITY / CLINIQUE
_RULE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"\b{re.escape(k)}\b" if k in _WHOLE_WORD else rf"\b{re.escape(k)}"), cat)
    for k, cat in _RULES.items()
]


def _rule_category(description: str) -> str | None:
    d = description.lower()
    for pattern, cat in _RULE_PATTERNS:
        if pattern.search(d):
            return cat
    return None


def _load_sklearn():
    """Optional: the feedback-retrained classical model, if enabled + available.

    Set AEGIS_USE_SKLEARN=1 to route the non-rule path through it (closing the
    feedback loop: corrections -> retrain -> used here) instead of the LLM.
    """
    if not os.getenv("AEGIS_USE_SKLEARN"):
        return None
    from aegis.finetune import sklearn_model

    return sklearn_model.load() if sklearn_model.is_available() else None


# Remembered LLM answers, so the second cold start doesn't pay for the same merchants again.
# Local and private (AEGIS_HOME/artifacts); keyed by model, so changing models re-asks.
_CACHE_FILE = ARTIFACTS_DIR / "category_cache.json"
_WORKERS = int(os.getenv("AEGIS_LLM_WORKERS") or 8)


def _model_key() -> str:
    from aegis.config import FT_MODEL

    return FT_MODEL or CHEAP_MODEL


def _load_cache() -> dict[str, str]:
    try:
        data = json.loads(_CACHE_FILE.read_text())
        return data.get("categories", {}) if data.get("model") == _model_key() else {}
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict[str, str]) -> None:
    try:
        _CACHE_FILE.write_text(json.dumps({"model": _model_key(), "categories": cache}))
    except OSError:
        pass  # a cache that can't be written only costs speed


@trace("ingestion.categorize")
def categorize(transactions: list[Transaction], use_llm: bool = True) -> list[Transaction]:
    """rules -> bank's own label -> classical ML -> remembered LLM answer -> LLM (parallel)."""
    client = get_client() if use_llm else None
    sk = _load_sklearn()
    pending: dict[str, list[Transaction]] = {}
    for t in transactions:
        cat = _rule_category(t.description) or source_category(t.source_category)
        if cat is None and sk is not None:
            cat = str(sk.predict([t.description])[0])
        if cat is None and client is not None:
            pending.setdefault(t.description, []).append(t)  # identical merchants: one call
            continue
        t.category = cat or "Other"
    if pending:
        cache = _load_cache()
        todo = [d for d in pending if d not in cache]
        if todo:
            # One LLM call per distinct merchant, in parallel: a cold start used to run them
            # one after another (about 2 minutes for ~100 transactions in a live test).
            with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
                for desc, cat in zip(todo, pool.map(lambda d: _try_llm_category(client, d), todo)):
                    if cat:  # a failed call is not remembered, so it is retried next time
                        cache[desc] = cat
            _save_cache(cache)
        for desc, txns in pending.items():
            for t in txns:
                t.category = cache.get(desc) or "Other"
    return transactions


CATEGORY_SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": "string", "enum": CATEGORIES}},
    "required": ["category"],
    "additionalProperties": False,
}


def _try_llm_category(client, description: str) -> str | None:
    """None when the LLM can't be reached (bad key, no credit, offline): answers still work."""
    try:
        return _llm_category(client, description)
    except Exception as exc:  # noqa: BLE001
        log.warning("LLM categorization unavailable: %s", type(exc).__name__)
        return None


def _llm_category(client, description: str) -> str:
    from aegis.config import FT_MODEL

    # If a fine-tuned model is configured, it was trained to emit the bare category.
    if FT_MODEL:
        resp = chat_completion(client, 
            model=FT_MODEL,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a bank transaction classifier. Respond with exactly "
                        "one category and nothing else. Categories: "
                        + ", ".join(CATEGORIES)
                    ),
                },
                {"role": "user", "content": description},
            ],
        )
        log_llm_call("ingestion.categorize", FT_MODEL, resp.usage)
        cat = resp.choices[0].message.content.strip()
        return cat if cat in CATEGORIES else "Other"

    resp = chat_completion(client, 
        model=CHEAP_MODEL,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "Classify the bank transaction into exactly one category. "
                    f"Respond as JSON {{\"category\": ...}}. Categories: {CATEGORIES}"
                ),
            },
            {"role": "user", "content": description},
        ],
        # The enum makes an out-of-list category impossible (strict structured output).
        response_format=json_schema_format("transaction_category", CATEGORY_SCHEMA),
    )
    log_llm_call("ingestion.categorize", CHEAP_MODEL, resp.usage)
    try:
        cat = json.loads(resp.choices[0].message.content)["category"]
        return cat if cat in CATEGORIES else "Other"
    except (json.JSONDecodeError, KeyError):
        return "Other"
