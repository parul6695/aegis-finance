from aegis.models import Transaction
from aegis.monitor.leaks import find_leaks


def _t(date, desc, amount, cat="Subscription"):
    return Transaction(date=date, description=desc, amount=amount, category=cat)


def test_duplicate_charge_same_day_same_amount():
    txns = [_t("2026-07-01", "GYM CO", 40.0, "Fitness"), _t("2026-07-01", "GYM CO", 40.0, "Fitness")]
    [f] = find_leaks(txns)
    assert f.kind == "duplicate_charge"
    assert f.monthly_impact == 40.0


def test_same_charge_on_different_days_is_not_a_duplicate():
    txns = [_t("2026-07-03", "NETFLIX", 15.49), _t("2026-07-18", "NETFLIX", 15.49)]
    assert find_leaks(txns) == []


def test_subscription_price_hike():
    txns = [_t("2026-07-10", "SPOTIFY USA", 10.99), _t("2026-08-03", "SPOTIFY USA", 12.99)]
    [f] = find_leaks(txns)
    assert f.kind == "price_hike"
    assert round(f.monthly_impact, 2) == 2.00


def test_refund_does_not_look_like_a_hike():
    txns = [_t("2026-07-10", "HULU", -17.99), _t("2026-08-10", "HULU", 17.99)]
    assert find_leaks(txns) == []


def test_price_drop_is_not_a_hike():
    txns = [_t("2026-07-10", "HULU", 17.99), _t("2026-08-10", "HULU", 12.99)]
    assert find_leaks(txns) == []
