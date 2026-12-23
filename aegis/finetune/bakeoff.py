"""Bake-off: base model vs fine-tuned model on the held-out test set.

Measures the three things that actually decide a fine-tuning ROI story:
accuracy, average latency, and cost. Writes artifacts/bakeoff.json and prints a
comparison table.

    uv run python scripts/run_bakeoff.py
"""
from __future__ import annotations

import json
import time

from aegis.config import ARTIFACTS_DIR, CHEAP_MODEL, DATA_DIR
from aegis.finetune.openai_finetune import classify, ft_model_id
from aegis.models import CATEGORIES
from aegis.observability.cost import price

_BAKEOFF_FILE = ARTIFACTS_DIR / "bakeoff.json"
_TEST_FILE = DATA_DIR / "finetune_test.jsonl"


def _load_test() -> list[dict]:
    return [json.loads(line) for line in _TEST_FILE.read_text().splitlines() if line.strip()]


def evaluate(model: str, label: str) -> dict:
    test = _load_test()
    correct = 0
    total_cost = 0.0
    total_ms = 0.0
    for row in test:
        start = time.perf_counter()
        pred, usage = classify(row["description"], model=model)
        total_ms += (time.perf_counter() - start) * 1000
        pred = pred if pred in CATEGORIES else "Other"
        correct += pred == row["category"]
        total_cost += price(
            CHEAP_MODEL,  # ft models are priced like their base for this estimate
            int(getattr(usage, "prompt_tokens", 0) or 0),
            int(getattr(usage, "completion_tokens", 0) or 0),
        )
    n = len(test)
    return {
        "label": label,
        "model": model,
        "n": n,
        "accuracy": round(correct / n, 3),
        "avg_latency_ms": round(total_ms / n, 1),
        "total_cost_usd": round(total_cost, 6),
    }


def evaluate_sklearn() -> dict | None:
    """Classical-ML path: local, $0, sub-ms — no API call."""
    from aegis.finetune import sklearn_model

    if not sklearn_model.is_available():
        return None
    test = _load_test()
    correct = 0
    total_ms = 0.0
    for row in test:
        start = time.perf_counter()
        pred = sklearn_model.predict(row["description"])
        total_ms += (time.perf_counter() - start) * 1000
        correct += pred == row["category"]
    n = len(test)
    return {
        "label": "classical ML (TF-IDF+LR)",
        "model": "sklearn",
        "n": n,
        "accuracy": round(correct / n, 3),
        "avg_latency_ms": round(total_ms / n, 3),
        "total_cost_usd": 0.0,
    }


def run() -> dict:
    results = []
    sk = evaluate_sklearn()
    if sk:
        results.append(sk)
    results.append(evaluate(CHEAP_MODEL, f"base LLM ({CHEAP_MODEL})"))
    ft = ft_model_id()
    if ft:
        results.append(evaluate(ft, "fine-tuned LLM"))
    _BAKEOFF_FILE.write_text(json.dumps(results, indent=2))
    _print(results)
    return {"results": results}


def _print(results: list[dict]) -> None:
    print("\n" + "=" * 68)
    print("FINE-TUNING BAKE-OFF (held-out test set)")
    print("=" * 68)
    print(f"{'model':<22}{'accuracy':>10}{'avg latency':>14}{'cost':>12}")
    print("-" * 68)
    for r in results:
        print(f"{r['label']:<26}{r['accuracy']:>8.1%}{r['avg_latency_ms']:>12.1f}ms"
              f"{r['total_cost_usd']:>12.4f}")
    print("=" * 68)

    best_acc = max(results, key=lambda r: r["accuracy"])
    cheapest = min(results, key=lambda r: r["total_cost_usd"])
    fastest = min(results, key=lambda r: r["avg_latency_ms"])
    print(f"Best accuracy : {best_acc['label']} ({best_acc['accuracy']:.1%})")
    print(f"Cheapest      : {cheapest['label']} (${cheapest['total_cost_usd']:.4f})")
    print(f"Fastest       : {fastest['label']} ({fastest['avg_latency_ms']:.1f} ms)")
    if not any(r["model"] not in ("sklearn",) and r["label"].startswith("fine-tuned") for r in results):
        print("(fine-tuned LLM slot empty — OpenAI self-serve FT deprecated; use QLoRA in Colab)")
    print()
