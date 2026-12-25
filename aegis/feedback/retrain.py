"""Close the loop: fold user corrections into training data and retrain, measured fairly.

Two different questions, never mixed into one number:
- Did it get better in general? Scored on HELD-OUT examples only: hand-labelled transactions
  whose merchant is in none of the corrections. Testing on the corrected items themselves would
  mostly measure memory.
- Did it take the corrections? A plain count of corrected items the new model now gets right.
  These are training examples, so this is reported as a count, never as accuracy.

A new model that does worse on the held-out examples than the one in use is discarded.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.feedback.store import GOLDEN_REAL, corrected_pairs  # noqa: E402
from aegis.finetune import dataset  # noqa: E402
from aegis.finetune.sklearn_model import _MODEL_FILE  # noqa: E402


# Below this many held-out examples, one answer moves the score too much to mean anything.
MIN_HELD_OUT = 10


def _merchant(description: str) -> str:
    """"CAFE ROMA #12 SEATTLE" and "CAFE ROMA #48 AUSTIN" are one merchant: the first two words."""
    return " ".join(re.findall(r"[a-z]+", description.lower())[:2])


def held_out(golden: list[tuple[str, str]], corrections: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Labelled examples whose merchant appears in no correction."""
    seen = {_merchant(d) for d, _ in corrections}
    return [(d, c) for d, c in golden if _merchant(d) not in seen]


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


def _correct(pipe, rows: list[tuple[str, str]]) -> int:
    return sum(p == c for p, (_, c) in zip(pipe.predict([d for d, _ in rows]), rows)) if rows else 0


def _save(pipe) -> None:
    tmp = _MODEL_FILE.with_suffix(".tmp")
    joblib.dump(pipe, tmp)
    os.replace(tmp, _MODEL_FILE)  # never leave a half-written model behind


def run() -> dict:
    fb = corrected_pairs()
    test = held_out(_load_golden(), fb)
    base_pairs = [(r["description"], r["category"]) for r in dataset.generate()]

    # "Before" is the model in use now; a first retrain is compared with one trained on no corrections.
    before_pipe = joblib.load(_MODEL_FILE) if _MODEL_FILE.exists() else _train(base_pairs)
    new_pipe = _train(base_pairs + fb)
    before, after = _correct(before_pipe, test), _correct(new_pipe, test)
    measurable = len(test) >= MIN_HELD_OUT
    kept = bool(fb) and not (measurable and after < before)
    if kept:
        _save(new_pipe)
    return {
        "corrections": len(fb),
        "corrections_learned": _correct(new_pipe, fb),
        "held_out": len(test),
        "held_out_before": before,
        "held_out_after": after,
        "measurable": measurable,
        "saved": kept,
    }


def format_summary(s: dict) -> str:
    if not s["corrections"]:
        return "No corrections yet. Fix a category above, save it, then retrain."
    n = s["held_out"]
    lines = [f"- Corrections it now gets right: {s['corrections_learned']} of {s['corrections']} (it trained on these)"]
    if s["measurable"]:
        lines.append(f"- Accuracy on {n} transactions it never saw: "
                     f"{s['held_out_before'] / n:.0%} -> {s['held_out_after'] / n:.0%}")
    else:
        lines.append(f"- Accuracy on transactions it never saw: not measured yet ({n} labelled; needs {MIN_HELD_OUT})")
    head = ("**New model saved.**" if s["saved"] else
            "**New model discarded:** it did worse on transactions it never saw. The current model stays in use.")
    return head + "\n" + "\n".join(lines)


if __name__ == "__main__":
    print(format_summary(run()))
