from conftest import write_csv

from aegis import analysis
from aegis.config import SAMPLE_STATEMENT


def test_bundled_sample_ships_inside_the_package():
    # Regression: 0.1.0's wheel had no sample data, so `uvx aegis-finance-mcp`
    # crashed without aggregator creds. The sample must live under aegis/.
    assert SAMPLE_STATEMENT.exists()
    assert "aegis" in SAMPLE_STATEMENT.parts


def test_falls_back_to_sample_when_nothing_configured(statements_dir):
    assert analysis.data_source() == "sample"
    summary = analysis.spending_summary()
    assert summary["data_source"] == "sample"
    assert summary["transactions"] > 0


def test_sample_spend_excludes_payments_and_credits(statements_dir):
    s = analysis.spending_summary()
    assert s["total_spend"] > 0
    assert all(v > 0 for v in s["by_category"].values())
    # The sample has a -200.00 payment; it must not reduce or appear in spend.
    assert s["total_spend"] == round(sum(s["by_category"].values()), 2)


def test_sample_finds_the_spotify_price_hike(statements_dir):
    kinds = {f["kind"] for f in analysis.scan_leaks()["findings"]}
    assert "price_hike" in kinds


def test_user_statements_take_priority_over_sample(statements_dir):
    write_csv(statements_dir / "jan.csv", ["01/05/2026,01/06/2026,WHOLE FOODS MKT,100.00,Groceries"])
    assert analysis.data_source() == "statements"
    s = analysis.spending_summary()
    assert s["data_source"] == "statements"
    assert s["total_spend"] == 100.0
    assert s["by_category"] == {"Groceries": 100.0}


def test_overlapping_exports_are_deduplicated(statements_dir):
    row = "01/05/2026,01/06/2026,WHOLE FOODS MKT,100.00,Groceries"
    write_csv(statements_dir / "a.csv", [row])
    write_csv(statements_dir / "b.csv", [row, "01/09/2026,01/10/2026,TRADER JOES,20.00,Groceries"])
    assert analysis.spending_summary()["total_spend"] == 120.0


def test_real_double_charge_inside_one_statement_is_kept(statements_dir):
    row = "01/05/2026,01/06/2026,PLANET FITNESS,24.99,Services"
    write_csv(statements_dir / "jan.csv", [row, row])
    findings = analysis.scan_leaks()["findings"]
    assert [f["kind"] for f in findings] == ["duplicate_charge"]


def test_non_statement_files_are_ignored(statements_dir):
    (statements_dir / "notes.txt").write_text("not a statement")
    assert analysis.data_source() == "sample"


def test_credit_card_negative_balance_is_credit_not_debt():
    owed, status = analysis.balance_status(-42.5, "Credit_Card")
    assert owed == 0.0
    assert "credit" in status


def test_credit_card_positive_balance_is_owed():
    owed, _ = analysis.balance_status(120, "Credit_Card")
    assert owed == 120.0
