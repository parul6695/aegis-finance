import pytest

from aegis.ingestion.categorizer import _rule_category, categorize
from aegis.models import CATEGORIES, Transaction


@pytest.mark.parametrize(
    "desc,expected",
    [
        ("WHOLE FOODS MKT #10234 AUSTIN TX", "Groceries"),
        ("SQ *TRADER JOES #445 AUSTIN TX", "Groceries"),
        ("NETFLIX.COM 866-579-7172 CA", "Subscription"),
        ("SHELL OIL 57542136 AUSTIN TX", "Transport"),
        ("QUALITY INN", "Travel"),
        ("AMTRAK 7263", "Travel"),
        ("AMC ONLINE 8883672369 NY", "Entertainment"),
    ],
)
def test_rules_match_known_merchants(desc, expected):
    assert _rule_category(desc) == expected


@pytest.mark.parametrize(
    "desc",
    ["WINN-DIXIE #123", "DINNER CLUB", "SHELLFISH SHACK", "CHAMCHAM BAKERY", "SHULU ROAD"],
)
def test_short_rules_do_not_match_inside_words(desc):
    # Regression: bare substring matching sent these to Travel/Transport/etc.
    assert _rule_category(desc) is None


def test_offline_unknowns_fall_back_to_other():
    txns = [Transaction(date="2026-01-01", description="MYSTERY MERCHANT 42", amount=9.0)]
    categorize(txns)
    assert txns[0].category == "Other"


def test_every_rule_targets_a_known_category():
    from aegis.ingestion.categorizer import _RULES

    assert set(_RULES.values()) <= set(CATEGORIES)
