"""The daily check: retries when offline, never fails silently, runs once a day, easy on/off."""
import json
import plistlib
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from aegis import analysis
from aegis.monitor import alerts, daily
from aegis.sources import sophtron_source

NOW = datetime(2026, 12, 30, 8, 0)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Linked cards, everything working; tests break one thing at a time."""
    w = {"online": True, "error": None, "checks": 0, "told": [], "sleeps": 0}

    def refresh():
        w["checks"] += 1
        if w["error"]:
            raise w["error"]

    monkeypatch.setattr(daily, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.setattr(daily.config, "has_sophtron", lambda: True)
    monkeypatch.setattr(daily, "_online", lambda: w["online"])
    monkeypatch.setattr(daily.time, "sleep", lambda s: w.__setitem__("sleeps", w["sleeps"] + 1))
    monkeypatch.setattr(daily, "wait_for_internet", lambda s: w["online"])
    monkeypatch.setattr(daily, "_refresh_cards", refresh)
    monkeypatch.setattr(daily, "_money_alerts", lambda: None)
    monkeypatch.setattr(daily, "_accuracy_check", lambda: None)
    monkeypatch.setattr(daily, "_mac_notify", lambda *a: None)
    monkeypatch.setattr("aegis.notify.notifier.notify", lambda t, m: w["told"].append(m) or True)
    return w


def tick(now, at="08:00"):
    return daily.run(scheduled=True, at=at, now=now)


def test_runs_once_a_day_even_though_it_wakes_every_hour(world):
    tick(NOW - timedelta(hours=1))
    assert world["checks"] == 0  # before the chosen time
    for h in range(5):
        tick(NOW + timedelta(hours=h))
    assert world["checks"] == 1
    tick(NOW + timedelta(days=1))
    assert world["checks"] == 2


def test_a_laptop_that_was_off_at_the_chosen_time_catches_up(world):
    tick(NOW + timedelta(hours=10))
    assert world["checks"] == 1


def test_offline_is_retried_an_hour_later_without_bothering_you(world):
    world["online"] = False
    assert tick(NOW) == 1 and world["checks"] == 0
    world["online"] = True
    assert tick(NOW + timedelta(hours=1)) == 0 and world["checks"] == 1
    assert world["told"] == [] and json.loads(daily.STATUS_FILE.read_text())["problem"] is None


def test_you_are_told_once_a_day_when_it_keeps_failing(world):
    world["error"] = urllib.error.URLError("timed out")
    for h in range(6):
        tick(NOW + timedelta(hours=h))
    assert len(world["told"]) == 1 and "Sophtron did not answer" in world["told"][0]


def test_you_are_told_when_offline_for_days(world):
    tick(NOW)
    world["online"] = False
    tick(NOW + timedelta(days=1))
    assert world["told"] == []
    tick(NOW + timedelta(days=3))
    assert len(world["told"]) == 1 and "2026-12-30" in world["told"][0]


@pytest.mark.parametrize("error, reason", [
    (TimeoutError("read"), "did not answer"),
    (urllib.error.HTTPError("u", 401, "no", {}, None), "did not accept your keys"),
    (ValueError("odd reply"), "unexpected error (ValueError)"),
])
def test_no_error_is_silent(world, error, reason):
    world["error"] = error
    assert tick(NOW) == 1
    assert reason in json.loads(daily.STATUS_FILE.read_text())["problem"]


def test_an_alert_that_did_not_reach_the_phone_is_retried(world, monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(alerts, "SEEN_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(daily, "_mac_notify", lambda *a: None)
    monkeypatch.setattr(alerts, "notify", lambda *a: False)
    with pytest.raises(daily.CheckFailed):
        daily._money_alerts()  # the sample has one price increase
    monkeypatch.setattr(alerts, "notify", lambda *a: True)
    daily._money_alerts()


def test_never_alerts_about_sample_charges(world, monkeypatch):
    monkeypatch.setattr(daily.config, "has_sophtron", lambda: False)
    monkeypatch.setattr(daily, "_money_alerts", lambda: pytest.fail("checked the sample"))
    assert analysis.data_source() == "sample"
    assert tick(NOW) == 0
    assert json.loads(daily.STATUS_FILE.read_text())["result"] == "no data"


def test_statement_files_are_checked_without_linked_cards_or_internet(world, monkeypatch):
    called = []
    world["online"] = False
    monkeypatch.setattr(daily.config, "has_sophtron", lambda: False)
    monkeypatch.setattr(analysis, "data_source", lambda: "statements")
    monkeypatch.setattr(daily, "_money_alerts", lambda: called.append(1))
    assert tick(NOW) == 0 and called == [1]


def test_waits_for_wifi_after_waking(monkeypatch):
    answers = iter([False, False, True])
    monkeypatch.setattr(daily, "_online", lambda: next(answers))
    slept = []
    assert daily.wait_for_internet(180, sleep=slept.append) and len(slept) == 2


def test_only_reads_are_repeated(monkeypatch):
    calls = []

    def fail(req, timeout):
        calls.append(req.full_url)
        raise urllib.error.URLError("no reply")

    monkeypatch.setattr(sophtron_source.urllib.request, "urlopen", fail)
    monkeypatch.setattr(sophtron_source, "READ_RETRIES", 2)
    monkeypatch.setattr(sophtron_source, "RETRY_WAIT_S", 0)
    client = sophtron_source.SophtronClient(user_id="u", access_key="a2V5")
    for call, tries in ((lambda: client.get_accounts("x"), 3), (lambda: client.refresh_account("x"), 1)):
        calls.clear()
        with pytest.raises(urllib.error.URLError):
            call()
        assert len(calls) == tries


def test_report_is_quiet_only_when_all_is_well():
    ok = {"name": "Rewards Card", "status": "success"}
    assert daily.report([ok], None)[0] is False
    assert "run_sophtron.py --refresh" in daily.report([{**ok, "status": "needs_mfa"}], None)[2]
    assert "Rewards Card (failed)" in daily.report([{**ok, "status": "failed"}], None)[2]
    assert daily.report([ok], "Data may be out of date: x.")[0] and daily.report([], None)[0]


# --- The on/off switch (launchctl is faked: tests never touch the real job) ---

@pytest.fixture
def mac(tmp_path, monkeypatch):
    calls = []

    class Done:
        returncode, stderr = 0, ""

    monkeypatch.setattr(daily.sys, "platform", "darwin")
    monkeypatch.setattr(daily, "PLIST", tmp_path / "LaunchAgents" / "job.plist")
    monkeypatch.setattr(daily, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.setattr(daily, "LOG_FILE", tmp_path / "logs" / "daily.log")
    monkeypatch.setattr(daily, "_launchctl", lambda *a: calls.append(a[0]) or Done())
    monkeypatch.setattr(daily, "_command", lambda: ["/opt/uv/bin/uv", "run"])
    return calls


def test_on_off_and_status(mac, capsys):
    assert daily.main([]) == 0 and "OFF" in capsys.readouterr().out
    assert daily.main(["on", "--at", "7:30"]) == 0
    plist = plistlib.loads(daily.PLIST.read_bytes())
    assert plist["ProgramArguments"][-4:] == ["run", "--scheduled", "--at", "07:30"]
    assert plist["StartCalendarInterval"] == {"Minute": 30} and plist["RunAtLoad"] is True
    capsys.readouterr()
    daily.main(["status"])
    assert "ON, every day at 07:30" in capsys.readouterr().out
    assert daily.main(["off"]) == 0 and not daily.PLIST.exists()
    daily.main(["off"])
    assert "already OFF" in capsys.readouterr().out


def test_a_bad_time_is_refused(mac):
    with pytest.raises(SystemExit):
        daily.main(["on", "--at", "8am"])


def test_uvx_is_told_to_install_first(mac, monkeypatch, capsys):
    monkeypatch.setattr(daily, "_command", lambda: None)
    assert daily.main(["on"]) == 1 and "uv tool install" in capsys.readouterr().out
    assert not daily.PLIST.exists()


def test_a_job_from_before_0_3_4_still_runs():
    script = Path(__file__).resolve().parents[1] / "scripts" / "sophtron_daily_refresh.py"
    assert 'main(args or ["run"])' in script.read_text()
