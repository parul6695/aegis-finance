"""Daily unattended refresh: notify only when action is needed; launchd job is well-formed."""
import importlib.util
import plistlib
from pathlib import Path

_PATH = Path(__file__).resolve().parents[1] / "scripts" / "sophtron_daily_refresh.py"
_spec = importlib.util.spec_from_file_location("sophtron_daily_refresh", _PATH)
daily = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(daily)


def test_quiet_when_everything_refreshed_and_fresh():
    should, _, msg = daily.report([{"name": "Rewards Card", "status": "success"}], None)
    assert should is False and "current" in msg


def test_notifies_with_the_command_when_a_bank_wants_verification():
    should, title, msg = daily.report([{"name": "Rewards Card", "status": "needs_mfa"}], None)
    assert should and "attention" in title
    assert "Rewards Card" in msg and "run_sophtron.py --refresh" in msg


def test_notifies_on_failures_and_on_stale_data_even_after_a_success():
    should, _, msg = daily.report([{"name": "Card", "status": "failed"}], None)
    assert should and "Card (failed)" in msg
    should, _, msg = daily.report([{"name": "Card", "status": "success"}], "Data may be out of date: x.")
    assert should and "out of date" in msg


def test_no_cards_is_reported():
    assert daily.report([], None)[0] is True


def test_without_linked_accounts_the_daily_job_still_checks_statements(monkeypatch):
    from aegis import config
    called = []
    monkeypatch.setattr(config, "has_sophtron", lambda: False)
    monkeypatch.setattr(daily, "_money_alerts", lambda: called.append(1))
    monkeypatch.setattr(daily, "_accuracy_check", lambda: called.append(2))
    assert daily.run_once() == 0 and called == [1, 2]


def test_launchd_job_runs_the_script_daily_through_uv(tmp_path):
    plist = plistlib.loads(daily.build_plist(7, 30, "/opt/uv/bin/uv", Path("/proj/aegis-finance"), tmp_path))
    assert plist["Label"] == daily.LABEL
    assert plist["StartCalendarInterval"] == {"Hour": 7, "Minute": 30}
    args = plist["ProgramArguments"]
    assert args[0] == "/opt/uv/bin/uv" and "--no-config" in args and args[-1] == "scripts/sophtron_daily_refresh.py"
    assert plist["RunAtLoad"] is False and plist["StandardOutPath"].startswith(str(tmp_path))
