"""Quality gate: categorization accuracy on the committed golden set must not regress.

Runs offline (rules only), so it is free and deterministic in CI. LLM-path evals that
need API keys stay in `aegis.eval.run_metrics` and run on demand.
"""
from aegis.eval import run_eval


def test_offline_categorization_meets_threshold():
    acc = run_eval.run(run_eval.GOLDEN, run_eval.THRESHOLD)
    assert acc >= run_eval.THRESHOLD, f"accuracy {acc:.1%} below gate {run_eval.THRESHOLD:.0%}"


def test_empty_private_golden_falls_back_to_committed_set(tmp_path, monkeypatch):
    empty = tmp_path / "golden_real.jsonl"
    empty.write_text("")
    monkeypatch.setattr(run_eval, "PRIVATE_GOLDEN", empty)
    assert run_eval.default_golden() == run_eval.GOLDEN


def test_promote_with_no_corrections_writes_no_empty_golden(tmp_path, monkeypatch):
    from aegis.feedback import store

    golden = tmp_path / "golden_real.jsonl"
    monkeypatch.setattr(store, "GOLDEN_REAL", golden)
    monkeypatch.setattr(store, "corrected_pairs", lambda: [])
    assert store.promote_to_golden()["golden_size"] == 0
    assert not golden.exists()
