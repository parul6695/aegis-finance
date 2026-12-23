"""Close the loop: fold user corrections into training data and retrain, with a
measured before/after on the real golden set.

Baseline = classical-ML categorizer trained on synthetic data only.
Improved  = same, plus the user's real corrections (feedback + promoted golden items).
Both are scored on private/golden_real.jsonl, so you see the exact lift from feedback.
The improved model is persisted to the same path the categorizer/bake-off use.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.feedback.store import GOLDEN_REAL, corrected_pairs  # noqa: E402
from aegis.finetune import dataset  # noqa: E402
from aegis.finetune.sklearn_model import _MODEL_FILE  # noqa: E402


def _load_golden() -> list[tuple[str, str]]:
    if not GOLDEN_REAL.exists():
        return []
    rows = [json.loads(l) for l in GOLDEN_REAL.read_text().splitlines() if l.strip()]
    return [(r["description"], r["expected_category"]) for r in rows]


def _train(pairs: list[tuple[str, str]]):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1)),
        ("clf", LogisticRegression(max_iter=1000, C=10)),
    ])
    pipe.fit([p[0] for p in pairs], [p[1] for p in pairs])
    return pipe


def _accuracy(pipe, golden: list[tuple[str, str]]) -> float:
    if not golden:
        return 0.0
    preds = pipe.predict([g[0] for g in golden])
    return sum(p == g[1] for p, g in zip(preds, golden)) / len(golden)


def run() -> dict:
    golden = _load_golden()
    fb = corrected_pairs()
    base_pairs = [(r["description"], r["category"]) for r in dataset.generate()]

    before_pipe = _train(base_pairs)
    before = _accuracy(before_pipe, golden)

    improved_pipe = _train(base_pairs + fb)
    after = _accuracy(improved_pipe, golden)

    joblib.dump(improved_pipe, _MODEL_FILE)  # persist the improved model for the product

    summary = {
        "golden_size": len(golden),
        "corrections_used": len(fb),
        "train_before": len(base_pairs),
        "train_after": len(base_pairs) + len(fb),
        "accuracy_before": before,
        "accuracy_after": after,
        "delta": after - before,
        "model_path": str(_MODEL_FILE),
    }
    return summary


def format_summary(s: dict) -> str:
    if not s.get("golden_size"):
        return "No golden set yet — correct a few categories first."
    return (
        f"Retrained classical-ML categorizer.\n"
        f"- Corrections folded in: {s['corrections_used']}\n"
        f"- Training examples: {s['train_before']} -> {s['train_after']}\n"
        f"- Accuracy on golden set: {s['accuracy_before']:.0%} -> {s['accuracy_after']:.0%} "
        f"({s['delta']:+.0%})\n"
        f"- Saved improved model to {s['model_path']}"
    )


if __name__ == "__main__":
    print(format_summary(run()))
