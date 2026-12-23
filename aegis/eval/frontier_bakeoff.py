"""Frontier model bake-off — compare LLMs on the transaction-categorizer task.

For each model we run the SAME golden set and report accuracy, average latency,
total tokens, and an estimated cost. This is the "weigh up the leading models and
pick the best one for a task" skill — a concrete cost-vs-accuracy comparison.

With AEGIS_GATEWAY_API_KEY set (OpenRouter by default), every model goes through the
gateway, so one key compares OpenAI, Anthropic, Google and open-weight models. Without it,
falls back to OPENAI_API_KEY and OpenAI models only. Choose models with
AEGIS_FRONTIER_MODELS="openai/gpt-4o-mini,anthropic/claude-haiku-5.5,...". Plain names
("gpt-4o-mini") are treated as OpenAI models.

Golden rows may use either `expected_category` (eval set) or `category` (fine-tune test
split). Results are saved to artifacts/frontier_bakeoff.json with a timestamp.

Per-token prices are pulled live from OpenRouter's public price list (no key needed);
if that can't be reached we fall back to the small built-in table.

    uv run --no-config python -m aegis.eval.frontier_bakeoff data/finetune_test.jsonl
    uv run --no-config python -m aegis.eval.frontier_bakeoff private/golden_real.jsonl
    # ^ real merchant strings: this sends them to every compared provider.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import ARTIFACTS_DIR, get_client, get_gateway_client  # noqa: E402
from aegis.llm import chat_completion  # noqa: E402
from aegis.models import CATEGORIES  # noqa: E402

GOLDEN = Path(__file__).with_name("golden_dataset.jsonl")
RESULTS_FILE = ARTIFACTS_DIR / "frontier_bakeoff.json"
_WORKERS = int(os.getenv("AEGIS_BAKEOFF_WORKERS", "8"))

# The models to compare. Add any OpenAI model your key can access.
# Default comparison: the shipped cheap model vs its predecessor and the next tier up.
MODELS = ["gpt-6-luna", "gpt-4o-mini", "gpt-6.1-terra"]

# USD per 1M tokens (input, output). Only used when live pricing can't be fetched.
# Update from https://openai.com/api/pricing if needed.
FALLBACK_PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.0),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6.2-sol": (2.00, 10.00),
}

_SYSTEM = (
    "You are a bank-transaction classifier. Respond with EXACTLY one category word "
    "and nothing else. Categories: " + ", ".join(CATEGORIES)
)


def _models() -> list[str]:
    env = os.getenv("AEGIS_FRONTIER_MODELS")
    return [m.strip() for m in env.split(",") if m.strip()] if env else MODELS


def _live_prices() -> dict[str, tuple[float, float]]:
    """Per-token (input, output) USD prices from OpenRouter's public model list.

    Keyed by plain OpenAI model name (e.g. 'gpt-4o'). Returns {} on any error, so the
    caller quietly falls back to FALLBACK_PRICES.
    """
    url = "https://openrouter.ai/api/v1/models"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "aegis-bakeoff"})
        with urllib.request.urlopen(req, timeout=15) as r:
            models = json.loads(r.read().decode())["data"]
    except Exception:
        return {}

    prices: dict[str, tuple[float, float]] = {}
    for m in models:
        slug = m.get("id", "")  # e.g. "anthropic/claude-haiku-5.5"
        pricing = m.get("pricing") or {}
        try:
            p = (float(pricing["prompt"]), float(pricing["completion"]))
        except (KeyError, TypeError, ValueError):
            continue
        prices[slug] = p
        if slug.startswith("openai/"):
            prices[slug.split("/", 1)[1]] = p  # plain OpenAI name -> same price
    return prices


def _cost(model: str, in_tokens: int, out_tokens: int, live: dict) -> float | None:
    """Estimated USD cost for one model's run. Prefers live per-token pricing."""
    if model in live:
        price_in, price_out = live[model]  # already per-token
        return in_tokens * price_in + out_tokens * price_out
    if model in FALLBACK_PRICES:
        price_in, price_out = FALLBACK_PRICES[model]  # per 1M tokens
        return in_tokens / 1e6 * price_in + out_tokens / 1e6 * price_out
    return None


def _parse_category(text: str) -> str:
    """Coerce the model's reply to one of our categories."""
    t = (text or "").strip()
    for c in CATEGORIES:  # exact match first
        if t.lower() == c.lower():
            return c
    for c in CATEGORIES:  # then a substring match
        if c.lower() in t.lower():
            return c
    return "Other"


def _classify(client, model: str, description: str) -> tuple[str, int, int]:
    """Ask the model for one category. Returns (category, input_tokens, output_tokens)."""
    resp = chat_completion(client, 
        model=model,
        temperature=0,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": description},
        ],
    )
    category = _parse_category(resp.choices[0].message.content)
    usage = resp.usage
    return category, usage.prompt_tokens, usage.completion_tokens


def _expected(row: dict) -> str:
    return row.get("expected_category") or row["category"]


def _score_model(client, model: str, golden: list[dict], live: dict) -> dict | None:
    """Run one model over the whole golden set (in parallel). None if unavailable."""

    def one(row):
        t0 = time.perf_counter()
        category, pt, ct = _classify(client, model, row["description"])
        return category == _expected(row), pt, ct, (time.perf_counter() - t0) * 1000

    try:
        _classify(client, model, golden[0]["description"])  # fail fast on access errors
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            rows = list(pool.map(one, golden))
    except Exception as e:  # e.g. no access to this model, or it was retired — skip it
        print(f"  skipped {model} ({type(e).__name__}: {str(e)[:100]})")
        return None

    in_tokens = sum(r[1] for r in rows)
    out_tokens = sum(r[2] for r in rows)
    return {
        "model": model,
        "accuracy": sum(r[0] for r in rows) / len(golden),
        "avg_latency_ms": sum(r[3] for r in rows) / len(rows),
        "tokens": in_tokens + out_tokens,
        "out_tokens": out_tokens,
        "est_cost_usd": _cost(model, in_tokens, out_tokens, live),
    }


def _print_table(results: list[dict]) -> None:
    results.sort(key=lambda r: r["accuracy"], reverse=True)
    print(f"\n{'model':<40}{'acc':>6}{'avg ms':>9}{'tokens':>9}{'out':>7}{'~cost':>11}")
    print("-" * 82)
    for r in results:
        cost = f"${r['est_cost_usd']:.5f}" if r["est_cost_usd"] is not None else "n/a"
        print(f"{r['model']:<40}{r['accuracy']:>6.0%}{r['avg_latency_ms']:>7.0f}ms"
              f"{r['tokens']:>9}{r['out_tokens']:>7}{cost:>11}")
    print("-" * 82)
    best = results[0]
    print(f"\nBest accuracy: {best['model']} ({best['accuracy']:.0%}). "
          f"The cost-vs-accuracy tradeoff is the selection story.")


def run(golden_path: Path = GOLDEN) -> list[dict]:
    gateway = get_gateway_client()
    client = gateway or get_client()
    if client is None:
        print("No LLM client: set AEGIS_GATEWAY_API_KEY (any provider) or OPENAI_API_KEY.")
        return []

    golden = [json.loads(line) for line in golden_path.read_text().splitlines() if line.strip()]
    models = _models()
    if gateway is not None:  # the gateway needs provider-prefixed slugs
        models = [m if "/" in m else f"openai/{m}" for m in models]
    live = _live_prices()
    price_source = "live (OpenRouter)" if live else "built-in fallback table"
    print(f"Bake-off on {len(golden)} examples | models: {', '.join(models)} "
          f"| prices: {price_source}\n")

    results = []
    for model in models:
        result = _score_model(client, model, golden, live)
        if result is not None:
            results.append(result)

    if results:
        _print_table(results)
        RESULTS_FILE.write_text(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(),
            "golden": golden_path.name,
            "n": len(golden),
            "via": "gateway" if gateway is not None else "openai",
            "results": results,
        }, indent=2))
        print(f"Saved -> {RESULTS_FILE}")
    return results


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else GOLDEN
    run(path)
