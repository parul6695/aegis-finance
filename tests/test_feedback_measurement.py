"""Retraining is measured on unseen merchants only, can't make things worse, and is watched daily."""
import json

import pytest

from aegis.eval import accuracy_watch
from aegis.feedback import retrain


class Model:
    """Answers from a dict; anything else is Other."""
    def __init__(self, known):
        self.known = known

    def predict(self, rows):
        return [self.known.get(r, "Other") for r in rows]


UNSEEN = [(f"{w} PLACE", "Dining") for w in ("ALFA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT",
                                            "GOLF", "HOTEL", "INDIA", "JULIET")]
FIX = [("CAFE ROMA #12", "Dining")]


@pytest.fixture
def world(tmp_path, monkeypatch):
    f = tmp_path / "model.joblib"
    monkeypatch.setattr(retrain, "_MODEL_FILE", f)
    monkeypatch.setattr(retrain, "corrected_pairs", lambda: FIX)
    monkeypatch.setattr(retrain, "_load_golden", lambda: UNSEEN + FIX + [("CAFE ROMA #48 AUSTIN", "Dining")])

    def setup(current, new):
        retrain._save(Model(current))
        monkeypatch.setattr(retrain, "_train", lambda pairs: Model(new))
        return f.read_bytes()
    return f, setup


def test_corrected_merchants_are_never_in_the_accuracy_score():
    test = retrain.held_out(UNSEEN + FIX + [("CAFE ROMA #48 AUSTIN", "Dining")], FIX)
    assert test == UNSEEN


def test_memorizing_a_correction_is_not_reported_as_better_accuracy(world):
    _, setup = world
    setup({}, dict(FIX))
    s = retrain.run()
    assert s["corrections_learned"] == 1 and s["held_out_before"] == s["held_out_after"] == 0
    assert "1 of 1 (it trained on these)" in retrain.format_summary(s)
    assert "0% -> 0%" in retrain.format_summary(s)


def test_a_worse_model_is_discarded(world):
    f, setup = world
    before = setup(dict(UNSEEN), dict(UNSEEN[:5] + FIX))
    s = retrain.run()
    assert s["saved"] is False and f.read_bytes() == before
    assert "discarded" in retrain.format_summary(s)


def test_too_few_unseen_examples_are_not_turned_into_a_percentage(world, monkeypatch):
    _, setup = world
    setup({}, dict(FIX))
    monkeypatch.setattr(retrain, "_load_golden", lambda: UNSEEN[:3] + FIX)
    text = retrain.format_summary(retrain.run())
    assert "not measured yet" in text and "%" not in text


def test_daily_check_alerts_once_when_accuracy_slips(tmp_path, monkeypatch):
    golden = tmp_path / "golden.jsonl"
    golden.write_text("\n".join(json.dumps({"description": f"SHOP {i}", "expected_category": "Dining"}) for i in range(20)))
    right, sent = {"n": 20}, []

    def fake(txns, use_llm):
        assert use_llm is False
        for i, t in enumerate(txns):
            t.category = "Dining" if i < right["n"] else "Other"

    monkeypatch.setattr(accuracy_watch, "PRIVATE_GOLDEN", golden)
    monkeypatch.setattr(accuracy_watch, "HISTORY", tmp_path / "h.jsonl")
    monkeypatch.setattr(accuracy_watch, "categorize", fake)
    monkeypatch.setattr(accuracy_watch, "notify", lambda t, m: sent.append(m) or True)
    assert accuracy_watch.check()["dropped"] is False
    right["n"] = 19  # 5 points: allowed
    assert accuracy_watch.check()["dropped"] is False
    right["n"] = 15
    assert accuracy_watch.check()["dropped"] is True
    accuracy_watch.check()
    assert len(sent) == 1 and "15 of your 20" in sent[0]
    assert "SHOP" not in (tmp_path / "h.jsonl").read_text()
