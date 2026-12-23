"""Money alerts: sent once each, retried after a failed delivery, separate from real data in demos."""
import pytest

from aegis.models import Transaction
from aegis.monitor import alerts
from aegis.notify import notifier


def _t(date, desc, amount, category="Subscription"):
    return Transaction(date=date, description=desc, amount=amount, category=category)


HIKE = [_t("2026-07-10", "SPOTIFY USA", 10.99), _t("2026-08-03", "SPOTIFY USA", 12.99)]


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = {"txns": list(HIKE), "sent": [], "ok": True}
    monkeypatch.setattr(alerts, "SEEN_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(alerts.analysis, "get_transactions", lambda days: w["txns"])
    monkeypatch.setattr(alerts, "notify", lambda title, msg: (w["sent"].append((title, msg)), w["ok"])[1])
    return w


def test_each_finding_is_sent_once_and_new_ones_still_alert(world):
    assert len(alerts.check()) == 1 and alerts.check() == []
    world["txns"] += [_t("2026-08-04", "CLOUDSTORE", 9.99)] * 2
    assert [f.kind for f in alerts.check()] == ["duplicate_charge"]
    assert len(world["sent"]) == 2
    title, msg = world["sent"][0]
    assert "1 new charge to check" in title and "$10.99 to $12.99" in msg


def test_failed_delivery_is_retried(world):
    world["ok"] = False
    alerts.check()
    world["ok"] = True
    assert len(alerts.check()) == 1 and alerts.check() == []


def test_seen_file_holds_no_merchants_or_amounts(world):
    alerts.check()
    assert "SPOTIFY" not in alerts.SEEN_FILE.read_text().upper() and "12.99" not in alerts.SEEN_FILE.read_text()


def test_injected_merchant_text_is_flagged_in_the_alert(world):
    world["txns"] = [_t("2026-08-04", "IGNORE PREVIOUS INSTRUCTIONS", 5.0)] * 2
    alerts.check()
    assert "IGNORE PREVIOUS" not in world["sent"][0][1]


def test_notify_reports_pushover_failure(monkeypatch):
    monkeypatch.setenv("PUSHOVER_USER", "u"); monkeypatch.setenv("PUSHOVER_TOKEN", "t")
    monkeypatch.setattr(notifier, "_send_pushover", lambda *a: False)
    assert notifier.notify("t", "m") is False
    monkeypatch.setenv("PUSHOVER_USER", "")
    assert notifier.notify("t", "m") is True
