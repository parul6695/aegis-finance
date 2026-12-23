"""Regressions found in live use (2026-12-14): Gradio 6 history, and silent stale feeds."""
from datetime import UTC, datetime, timedelta

from conftest import write_csv

from aegis import analysis
from aegis.chat.agent import _history_text


def _mdY(days_ago: int) -> str:
    return (datetime.now(UTC).date() - timedelta(days=days_ago)).strftime("%m/%d/%Y")


def test_gradio6_history_parts_become_plain_text():
    # Gradio 6 sends [{"type": "text", "text": ...}]; the Responses API rejects type "text".
    assert _history_text([{"type": "text", "text": "Where did my money go?"}]) == "Where did my money go?"
    assert _history_text("plain") == "plain"
    assert _history_text(None) == ""


def test_old_data_carries_a_plain_warning(statements_dir):
    d = _mdY(60)
    write_csv(statements_dir / "old.csv", [f"{d},{d},WHOLE FOODS MKT,10.00,Groceries"])
    s = analysis.spending_summary()
    assert s["data_warning"] and "out of date" in s["data_warning"]
    assert s["latest_transaction_date"]
    assert analysis.scan_leaks()["data_warning"]


def test_fresh_data_has_no_warning(statements_dir):
    d = _mdY(2)
    write_csv(statements_dir / "new.csv", [f"{d},{d},WHOLE FOODS MKT,10.00,Groceries"])
    assert analysis.spending_summary()["data_warning"] is None


def test_sample_data_is_never_flagged_stale(statements_dir):
    assert analysis.spending_summary()["data_warning"] is None
