"""Classical-ML categorizer: TF-IDF (char n-grams) + Logistic Regression.

The "classical ML" point on the rules -> classical ML -> LLM -> fine-tuned LLM
spectrum. Fully trainable and runnable with no GPU and no API — inference is
sub-millisecond and costs $0. Trained on the SAME dataset as the LLM fine-tune,
scored on the SAME held-out test set, so the bake-off is apples-to-apples.

    uv run python aegis/finetune/sklearn_model.py   # train + report
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import DATA_DIR, MODEL_DIR  # noqa: E402
from aegis.finetune.dataset import build  # noqa: E402

_MODEL_FILE = MODEL_DIR / "sklearn_categorizer.joblib"  # demo mode: artifacts/demo/


def _load_chat(path: Path) -> tuple[list[str], list[str]]:
    X, y = [], []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        msgs = json.loads(line)["messages"]
        X.append(next(m["content"] for m in msgs if m["role"] == "user"))
        y.append(next(m["content"] for m in msgs if m["role"] == "assistant"))
    return X, y


def train() -> dict:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    if not (DATA_DIR / "finetune_train.jsonl").exists():
        build()

    X_train, y_train = _load_chat(DATA_DIR / "finetune_train.jsonl")
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1)),
        ("clf", LogisticRegression(max_iter=1000, C=10)),
    ])
    pipe.fit(X_train, y_train)
    joblib.dump(pipe, _MODEL_FILE)
    return {"n_train": len(X_train), "model_path": str(_MODEL_FILE)}


def load():
    return joblib.load(_MODEL_FILE) if _MODEL_FILE.exists() else None


def predict(description: str) -> str:
    model = load()
    if model is None:
        raise RuntimeError("sklearn model not trained — run aegis/finetune/sklearn_model.py")
    return str(model.predict([description])[0])


def is_available() -> bool:
    return _MODEL_FILE.exists()


if __name__ == "__main__":
    info = train()
    print(f"Trained classical-ML categorizer on {info['n_train']} examples -> {info['model_path']}")
