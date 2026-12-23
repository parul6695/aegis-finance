"""Fixes from the live MCP test on real data (2026-12-16)."""
from datetime import UTC, datetime, timedelta

from aegis import analysis
from aegis.ingestion import categorizer
from aegis.models import CATEGORIES, Transaction


def _t(desc, src=None):
    return Transaction(date="2026-12-01", description=desc, amount=10.0, source_category=src)


# --- categories: medical bills, fees and services no longer fall into "Other" ----------------

def test_new_categories_exist_and_other_stays_last():
    assert {"Health", "Fees", "Personal Services"} <= set(CATEGORIES) and CATEGORIES[-1] == "Other"


def test_new_rules_and_their_false_positive_guards():
    r = categorizer._rule_category
    assert r("FOREIGN TRANSACTION FEE") == "Fees"
    assert r("PT *UW MEDICINE") == "Health"
    assert r("SMITH LIFE COACHING") == "Personal Services"
    assert r("GRAND HOSPITALITY GROUP") != "Health"   # not a hospital
    assert r("CLINIQUE BEAUTY") != "Health"           # not a clinic


def test_banks_own_label_is_used_before_any_model(monkeypatch):
    calls = []
    monkeypatch.setattr(categorizer, "get_client", lambda: object())
    monkeypatch.setattr(categorizer, "_llm_category", lambda c, d: calls.append(d) or "Shopping")
    txns = categorizer.categorize([_t("ZZ UNKNOWN 1", "Health & Wellness"), _t("ZZ UNKNOWN 2", "Fees & Adjustments")])
    assert [t.category for t in txns] == ["Health", "Fees"] and calls == []


# --- speed: one LLM call per distinct merchant, in parallel, remembered on disk ---------------

def test_llm_called_once_per_merchant_and_answers_are_remembered(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(categorizer, "_CACHE_FILE", tmp_path / "cache.json")
    monkeypatch.setattr(categorizer, "get_client", lambda: object())
    monkeypatch.setattr(categorizer, "_llm_category", lambda c, d: calls.append(d) or "Shopping")
    batch = [_t("ZZ SHOP A"), _t("ZZ SHOP A"), _t("ZZ SHOP B")]
    assert {t.category for t in categorizer.categorize(batch)} == {"Shopping"}
    assert sorted(calls) == ["ZZ SHOP A", "ZZ SHOP B"]           # duplicates share one call
    categorizer.categorize([_t("ZZ SHOP A"), _t("ZZ SHOP B")])
    assert len(calls) == 2                                       # second run: all from the cache


# --- accounts: deposit accounts owe nothing, names are recognizable, staleness is visible ------

def _accounts(monkeypatch, rows):
    monkeypatch.setattr(analysis, "get_accounts", lambda: rows)
    return {a["name"]: a for a in analysis.accounts_view()}


def test_checking_balance_is_not_reported_as_debt(monkeypatch):
    today = datetime.now(UTC).date().isoformat()
    v = _accounts(monkeypatch, [{"name": "TOTAL CHECKING", "type": "Checking", "balance": 1000.0,
                                 "due_date": None, "last_updated": today}])
    a = v["TOTAL CHECKING"]
    assert a["amount_owed"] is None and "nothing owed" in a["status"] and a["data_warning"] is None


def test_generic_card_name_gets_the_bank_and_a_paid_card_has_no_countdown(monkeypatch):
    today = datetime.now(UTC).date().isoformat()
    old_due = (datetime.now(UTC).date() - timedelta(days=55)).isoformat()
    v = _accounts(monkeypatch, [{"name": "Account", "bank": "Discover Card", "type": "Credit_Card",
                                 "balance": 0.0, "due_date": old_due, "last_updated": today}])
    a = v["Discover Card"]
    assert a["amount_owed"] == 0.0 and a["days_until_due"] is None and a["status"] == "nothing owed"


def test_stale_account_carries_a_warning(monkeypatch):
    old = (datetime.now(UTC).date() - timedelta(days=60)).isoformat()
    v = _accounts(monkeypatch, [{"name": "Card", "type": "Credit_Card", "balance": 50.0,
                                 "due_date": None, "last_updated": old}])
    assert "60 days ago" in v["Card"]["data_warning"]


def test_warehouse_clubs_are_groceries_even_when_the_bank_says_shopping():
    t = Transaction(date="2026-12-01", description="COSTCO WHSE #0001", amount=120.0, source_category="Shopping")
    assert categorizer.categorize([t])[0].category == "Groceries"
    assert categorizer._rule_category("SAFEWAY #1234") == "Groceries"
    assert categorizer._rule_category("ALDINE AUTO") != "Groceries"  # 'aldi' is whole-word only
