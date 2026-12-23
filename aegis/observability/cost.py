"""Cost & token accounting for LLM calls -> artifacts/llm_calls.jsonl.

Every LLM/embedding call logs its model, token usage, and computed USD cost. This
is the raw material for the ROI and cost-per-run metrics on the dashboard, and for
the "how do you measure ROI on an AI initiative?" question.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

from aegis.config import ARTIFACTS_DIR

_LLM_CALLS_FILE = ARTIFACTS_DIR / "llm_calls.jsonl"
log = logging.getLogger(__name__)

# USD per 1,000,000 tokens (input, output) for the shipped defaults. Add or override
# prices for any other model WITHOUT a code change via AEGIS_MODEL_PRICES, e.g.
#   AEGIS_MODEL_PRICES='{"my-model": {"input": 0.25, "output": 1.25}}'
# Local models (via AEGIS_LLM_BASE_URL) cost nothing per token: price them at 0.
PRICING: dict[str, dict[str, float]] = {
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "text-embedding-3-small": {"input": 0.02, "output": 0.0},
    # Current tiers, from OpenRouter's public price list on 2026-12-10. Re-check on refresh.
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "output": 5.00},
    "gpt-6.2-sol": {"input": 2.00, "output": 10.00},
    "gpt-6.2-astra": {"input": 8.00, "output": 40.00},
}
try:
    PRICING.update(json.loads(os.getenv("AEGIS_MODEL_PRICES") or "{}"))
except json.JSONDecodeError:
    log.warning("AEGIS_MODEL_PRICES is not valid JSON; ignoring it")

_WARNED: set[str] = set()


def _rates(model: str) -> dict[str, float] | None:
    """Exact name first, then without a provider prefix ("openai/gpt-4o" -> "gpt-4o")."""
    return PRICING.get(model) or PRICING.get(model.split("/", 1)[-1])


def is_priced(model: str) -> bool:
    return _rates(model) is not None


def price(model: str, prompt_tokens: int, completion_tokens: int = 0) -> float:
    """USD cost. Unknown models return 0.0, but log_llm_call marks them unpriced."""
    rates = _rates(model)
    if rates is None:
        if model not in _WARNED:
            _WARNED.add(model)
            log.warning("no price for model %r; cost logged as unpriced (set AEGIS_MODEL_PRICES)", model)
        return 0.0
    return round(
        (prompt_tokens * rates["input"] + completion_tokens * rates["output"]) / 1_000_000,
        6,
    )


def log_llm_call(name: str, model: str, usage) -> float:
    """Record one LLM call's tokens + cost. `usage` is an OpenAI `response.usage`."""
    # Chat Completions reports prompt/completion tokens; the Responses API input/output.
    prompt = int(getattr(usage, "prompt_tokens", None) or getattr(usage, "input_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", None) or getattr(usage, "output_tokens", 0) or 0)
    cost = price(model, prompt, completion)
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "name": name,
        "model": model,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cost_usd": cost,
        # False = the $0 above is unknown, not free. The dashboard should not trust it.
        "priced": is_priced(model),
    }
    with _LLM_CALLS_FILE.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return cost


def read_llm_calls() -> list[dict]:
    if not _LLM_CALLS_FILE.exists():
        return []
    calls = [json.loads(line) for line in _LLM_CALLS_FILE.read_text().splitlines() if line.strip()]
    for c in calls:
        # Logged before its model had a price: cost it now, from the tokens we kept.
        # The log file itself is left as written.
        if c.get("priced") is False and is_priced(c["model"]):
            c["cost_usd"] = price(c["model"], c.get("prompt_tokens", 0), c.get("completion_tokens", 0))
            c["priced"] = True
    return calls


def total_spend() -> float:
    return round(sum(c["cost_usd"] for c in read_llm_calls()), 6)


def unpriced_calls() -> int:
    """Calls whose model had no known price — their cost is missing from total_spend()."""
    return sum(1 for c in read_llm_calls() if c.get("priced") is False)
