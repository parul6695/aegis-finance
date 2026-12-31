"""The daily check, and the switch that turns it on and off.

    aegis-daily                  # is it on? when did it last work?
    aegis-daily on               # every day at 08:00 (or: on --at 07:30)
    aegis-daily off
    aegis-daily run              # check once, now

Each check asks Sophtron to refresh every linked credit card, then sends one alert per new
duplicate charge or price increase (alerts.py) and confirms that categories have not got worse
(eval/accuracy_watch.py). Without linked cards it checks your statement files. It never waits for
input: if a bank wants verification, you are told which command to run.

Scheduling is a per-user launchd job on a Mac. A laptop is often asleep, shut down or still joining
Wi-Fi at the chosen time, so the job wakes up every hour and at login, and does nothing unless
today's check is still due. A check that can't connect is tried again an hour later, and you are
told if it keeps failing.

Everything it records stays in artifacts/: daily_status.json and logs/daily.log (results only: no
codes, keys or transactions).
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from aegis import config

LABEL = "com.aegis.sophtron-refresh"  # unchanged since 0.3.0, so `on` replaces an older job
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
STATUS_FILE = config.MODEL_DIR / "daily_status.json"
LOG_FILE = config.ARTIFACTS_DIR / "logs" / "daily.log"

WAIT_FOR_INTERNET_S = 180
TELL_AFTER_TRIES = 3  # failed tries in one day before saying so
TELL_AFTER_DAYS = 2   # days without a good check before saying so


class CheckFailed(Exception):
    """Today's check could not finish; the message is shown to the user."""


class Offline(CheckFailed):
    pass


# --- What one check does ---------------------------------------------------------------------

def report(results: list[dict], warning: str | None) -> tuple[bool, str, str]:
    """Decide whether to notify, and what to say. Quiet only when everything is fine."""
    mfa = [r["name"] for r in results if r["status"] == "needs_mfa"]
    bad = [f"{r['name']} ({r['status']})" for r in results if r["status"] in ("failed", "timeout")]
    lines = []
    if mfa:
        lines.append(f"Verification needed for {', '.join(mfa)}. Run: "
                     "uv run --no-config python scripts/run_sophtron.py --refresh")
    if bad:
        lines.append(f"Refresh problem: {', '.join(bad)}.")
    if warning:
        lines.append(warning)
    if not results:
        lines.append("No linked credit cards found in Sophtron.")
    if not lines:
        return False, "Aegis: bank data refreshed", f"{len(results)} card(s) refreshed; data is current."
    return True, "Aegis: bank data needs attention", " ".join(lines)


def _mac_notify(title: str, message: str) -> None:
    if sys.platform != "darwin" or not shutil.which("osascript"):
        return
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
    subprocess.run(["osascript", "-e", f'display notification "{esc(message)}" with title "{esc(title)}"'],
                   check=False, capture_output=True)


def _online() -> bool:
    try:
        socket.getaddrinfo(urlparse(config.SOPHTRON_API_BASE).hostname, 443)
        return True
    except OSError:
        return False


def wait_for_internet(seconds: float, sleep=time.sleep) -> bool:
    """Right after a laptop wakes, Wi-Fi needs a moment."""
    for _ in range(max(1, int(seconds // 10))):
        if _online():
            return True
        sleep(10)
    return _online()


def _refresh_cards() -> None:
    from aegis import analysis
    from aegis.notify.notifier import notify
    from aegis.sources import sophtron_source
    from aegis.sources.sophtron_refresh import Prompter, refresh_account

    sophtron_source.READ_RETRIES = 2
    client = sophtron_source.SophtronClient()
    unattended = Prompter(interactive=False)  # never block on MFA in a scheduled job
    results = []
    for a in sophtron_source.dedupe_cards(sophtron_source.list_accounts()):
        r = refresh_account(client, a["account_id"], unattended)
        results.append({"name": a["name"], "status": r["status"]})
    analysis.reset_cache()
    should, title, message = report(results, analysis.spending_summary(analysis.DEFAULT_DAYS).get("data_warning"))
    print(f"{title}: {message}")
    if should:
        _mac_notify(title, message)
        notify(title, message)


def _money_alerts() -> None:
    from aegis.monitor import alerts

    new = alerts.check()
    if not new:
        print("No new charges to check.")
        return
    _mac_notify(*alerts.message(new))
    if alerts.unsent(new):
        raise CheckFailed("an alert could not be sent to your phone")


def _accuracy_check() -> None:
    from aegis.eval import accuracy_watch

    r = accuracy_watch.check()
    print("Category accuracy: too few checked transactions to measure." if r is None else
          f"Category accuracy without AI help: {r['right']} of {r['cases']} right" + (" (DROPPED)." if r["dropped"] else "."))


def check_now(wait_s: float) -> str:
    """One full check. Returns "ok" or "no data"; raises CheckFailed when it should be tried again."""
    from aegis import analysis

    linked = config.has_sophtron()
    if linked and not wait_for_internet(wait_s):
        raise Offline("no internet connection")
    try:
        if linked:
            _refresh_cards()
        elif analysis.data_source() == "sample" and not config.DEMO_SAMPLE:
            # Never send alerts about made-up charges to someone who hasn't added a statement yet.
            print(f"Nothing to check yet. Save a bank statement in {analysis.statements_folder()}, or link your cards.")
            return "no data"
        _money_alerts()
    except CheckFailed:
        raise
    except urllib.error.HTTPError as exc:
        raise CheckFailed("Sophtron did not accept your keys" if exc.code in (401, 403)
                          else f"Sophtron had a problem (error {exc.code})") from exc
    except (OSError, TimeoutError) as exc:
        if linked:
            raise CheckFailed("Sophtron did not answer") from exc
        raise
    _accuracy_check()
    return "ok"


# --- When it runs, and what it remembers -----------------------------------------------------

def _load() -> dict:
    try:
        return json.loads(STATUS_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _save(state: dict) -> None:
    STATUS_FILE.write_text(json.dumps(state, indent=2))


def _day(ts: str | None) -> str | None:
    return ts[:10] if ts else None


def is_due(state: dict, now: datetime, at: str) -> bool:
    return now.strftime("%H:%M") >= at and _day(state.get("last_ok")) != now.date().isoformat()


def _tell_about_failure(state: dict, now: datetime, offline: bool) -> None:
    """At most once a day, and only when it matters: one missed try fixes itself an hour later."""
    from aegis.notify.notifier import notify

    today = now.date().isoformat()
    since = state.get("last_ok") or state.get("first_try")
    too_long = datetime.fromisoformat(since) < now - timedelta(days=TELL_AFTER_DAYS)
    # Being offline is normal for a sleeping laptop, so on its own it only counts after days.
    if state.get("told") == today or not (too_long or (not offline and state["tries"] >= TELL_AFTER_TRIES)):
        return
    last = f"The last good check was on {_day(state['last_ok'])}." if state.get("last_ok") else "It has not worked yet."
    title, text = "Aegis: the daily check isn't working", f"Reason: {state['problem']}. {last} Aegis keeps trying every hour."
    _mac_notify(title, text)
    notify(title, text)
    state["told"] = today


def run(scheduled: bool = False, at: str = "00:00", now: datetime | None = None) -> int:
    now = now or datetime.now()
    state = _load()
    if scheduled and not is_due(state, now, at):
        return 0
    today = now.date().isoformat()
    print(f"[{now:%Y-%m-%d %H:%M}] Daily check")
    state["tries"] = state.get("tries", 0) + 1 if _day(state.get("last_try")) == today else 1
    state["last_try"] = now.isoformat(timespec="seconds")
    state.setdefault("first_try", state["last_try"])
    offline = False
    try:
        result = check_now(WAIT_FOR_INTERNET_S if scheduled else 10)
        state.update(last_ok=state["last_try"], problem=None, result=result)
        _save(state)
        return 0
    except CheckFailed as exc:
        state["problem"], offline = str(exc), isinstance(exc, Offline)
    except Exception as exc:  # noqa: BLE001 - a crash must be reported, not silent
        traceback.print_exc()
        state["problem"] = f"unexpected error ({type(exc).__name__})"
    print(f"Check not finished: {state['problem']}." + (" Trying again in an hour." if scheduled else ""))
    if scheduled:
        _tell_about_failure(state, now, offline)
    _save(state)
    return 1


# --- The switch ------------------------------------------------------------------------------

def _command() -> list[str] | None:
    """How launchd should start the check. None when run through uvx, whose files are temporary."""
    if config._IS_CHECKOUT:
        uv = shutil.which("uv")
        if uv:
            return [uv, "run", "--no-config", "--directory", str(config._PROJECT_DIR), "python", "-m", "aegis.monitor.daily"]
    if "archive-v" in sys.prefix:
        return None
    return [sys.executable, "-m", "aegis.monitor.daily"]


def build_plist(at: str, command: list[str], home: Path, log: Path) -> bytes:
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [*command, "run", "--scheduled", "--at", at],
        "StartCalendarInterval": {"Minute": int(at[3:])},  # hourly; run() decides whether a check is due
        "RunAtLoad": True,
        "WorkingDirectory": str(home),
        "EnvironmentVariables": {"PATH": f"{Path(command[0]).parent}:/usr/bin:/bin:/usr/sbin:/sbin",
                                 "PYTHONUNBUFFERED": "1", "AEGIS_HOME": str(home)},
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    })


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], check=False, capture_output=True, text=True)


def _domain() -> str:
    return f"gui/{os.getuid()}"


def is_on() -> bool:
    return PLIST.exists() and _launchctl("print", f"{_domain()}/{LABEL}").returncode == 0


def turn_on(at: str) -> int:
    if sys.platform != "darwin":
        print("The on/off switch works on a Mac only. Elsewhere, schedule `aegis-daily run` once a day.")
        return 1
    command = _command()
    if command is None:
        print("Install Aegis first, so the daily check has a permanent place to run from:\n"
              "  uv tool install aegis-finance-mcp\n  aegis-daily on")
        return 1
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    _launchctl("bootout", f"{_domain()}/{LABEL}")
    PLIST.write_bytes(build_plist(at, command, config.AEGIS_HOME, LOG_FILE))
    for _ in range(10):  # an old job can take a moment to stop
        r = _launchctl("bootstrap", _domain(), str(PLIST))
        if r.returncode == 0:
            break
        time.sleep(1)
    else:
        PLIST.unlink(missing_ok=True)
        print(f"Could not turn it on: {r.stderr.strip()}")
        return 1
    print(f"Daily check is ON, every day at {at}. If the laptop is asleep or off then, it runs when you're back.")
    print("Using Aegis on two computers? Keep this on for only one of them, or you get every alert twice.")
    return 0


def turn_off() -> int:
    was_on = PLIST.exists()
    _launchctl("bootout", f"{_domain()}/{LABEL}")
    PLIST.unlink(missing_ok=True)
    print("Daily check is OFF." if was_on else "Daily check was already OFF.")
    return 0


def _when(ts: str) -> str:
    return f"{datetime.fromisoformat(ts):%b %d at %H:%M}"


def status() -> int:
    state, on = _load(), is_on()
    if on:
        args = plistlib.loads(PLIST.read_bytes())["ProgramArguments"]
        at = args[args.index("--at") + 1] if "--at" in args else None
        print(f"Daily check: ON, every day at {at}" if at else "Daily check: ON (older version; run `aegis-daily on` to update it)")
    else:
        print("Daily check: OFF (turn it on with `aegis-daily on`)")
    print(f"Last good check: {_when(state['last_ok']) if state.get('last_ok') else 'none yet'}")
    if state.get("problem"):
        print(f"Last try: {_when(state['last_try'])}, not finished ({state['problem']})")
    elif state.get("result") == "no data":
        print("Nothing to check yet: add a statement or link your cards")
    print(f"Phone alerts: {'on' if os.getenv('PUSHOVER_USER') and os.getenv('PUSHOVER_TOKEN') else 'off (no Pushover keys)'}")
    print(f"Linked cards: {'yes' if config.has_sophtron() else 'no, using statement files'}")
    from aegis.analysis import short_path

    print(f"Settings: {short_path(config.AEGIS_HOME / '.env')}")
    return 0


def _time(value: str) -> str:
    try:
        return f"{datetime.strptime(value, '%H:%M'):%H:%M}"
    except ValueError:
        raise argparse.ArgumentTypeError("use 24-hour HH:MM, for example 08:00") from None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aegis-daily", description="Turn the daily money check on or off.")
    ap.add_argument("action", nargs="?", choices=["on", "off", "status", "run"], default="status")
    ap.add_argument("--at", type=_time, default="08:00", help="time of day, HH:MM (default 08:00)")
    ap.add_argument("--scheduled", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.action == "on":
        return turn_on(args.at)
    if args.action == "off":
        return turn_off()
    if args.action == "run":
        return run(args.scheduled, args.at)
    return status()


if __name__ == "__main__":
    raise SystemExit(main())
