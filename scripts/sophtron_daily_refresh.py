"""Daily check: refresh linked cards, then alert about new duplicate charges or price increases.

    uv run --no-config python scripts/sophtron_daily_refresh.py            # run once now
    uv run --no-config python scripts/sophtron_daily_refresh.py --install  # daily at 08:00
    uv run --no-config python scripts/sophtron_daily_refresh.py --install --at 07:30
    uv run --no-config python scripts/sophtron_daily_refresh.py --uninstall

Each run asks Sophtron to re-pull every linked credit card (one refresh per card; duplicate
links are skipped), then checks how fresh the data is. It never waits for input: if a bank
asks for verification (MFA), the refresh stops and you are told to run the interactive
command (`scripts/run_sophtron.py --refresh`). Then aegis/monitor/alerts.py sends each new
money finding once, and aegis/eval/accuracy_watch.py checks that categories have not got worse.
Without Sophtron, only those checks run, on your statement files. Quiet when
everything synced and nothing is new.

Notifications: a macOS notification, plus Pushover when PUSHOVER_USER / PUSHOVER_TOKEN are
set. Every run also writes artifacts/sophtron_refresh_status.json and a log line to
artifacts/logs/sophtron_refresh.log (statuses only: no codes, keys or transactions).

Scheduling uses a per-user launchd agent (~/Library/LaunchAgents), so it runs while you are
logged in; a run missed while the Mac sleeps happens on wake.
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LABEL = "com.aegis.sophtron-refresh"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
PROJECT = Path(__file__).resolve().parents[1]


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


def run_once() -> int:
    from aegis import analysis
    from aegis.config import ARTIFACTS_DIR, has_sophtron
    from aegis.notify.notifier import notify
    from aegis.sources.sophtron_refresh import Prompter, refresh_account
    from aegis.sources.sophtron_source import SophtronClient, list_accounts
    from scripts.run_sophtron import _dedupe_cards

    if not has_sophtron():
        _money_alerts()  # statement files: nothing to refresh, but still worth checking
        _accuracy_check()
        return 0
    client = SophtronClient()
    unattended = Prompter(interactive=False)  # never block on MFA in a scheduled job
    results = []
    for a in _dedupe_cards(list_accounts(), include_all=False):
        r = refresh_account(client, a["account_id"], unattended)
        results.append({"name": a["name"], "status": r["status"], "detail": r["detail"]})

    analysis.reset_cache()
    s = analysis.spending_summary(90)
    should, title, message = report(results, s.get("data_warning"))

    status = {"ts": datetime.now(UTC).isoformat(), "results": results,
              "latest_transaction_date": s.get("latest_transaction_date"),
              "data_warning": s.get("data_warning"), "notified": should}
    (ARTIFACTS_DIR / "sophtron_refresh_status.json").write_text(json.dumps(status, indent=2))
    logs = ARTIFACTS_DIR / "logs"
    logs.mkdir(exist_ok=True)
    with (logs / "sophtron_refresh.log").open("a") as f:
        f.write(f"{status['ts']} {' '.join(r['name'] + '=' + r['status'] for r in results)} "
                f"latest={status['latest_transaction_date']} notified={should}\n")

    print(f"{title}: {message}")
    if should:
        _mac_notify(title, message)
        notify(title, message)  # console, plus Pushover when configured
    _money_alerts()
    _accuracy_check()
    return 0


def _money_alerts() -> None:
    from aegis.monitor import alerts

    new = alerts.check()
    if new:
        _mac_notify(*alerts.message(new))
    else:
        print("No new charges to check.")


def _accuracy_check() -> None:
    from aegis.eval import accuracy_watch

    r = accuracy_watch.check()
    print("Category accuracy: too few checked transactions to measure." if r is None else
          f"Category accuracy without AI help: {r['right']} of {r['cases']} right" + (" (DROPPED)." if r["dropped"] else "."))


def build_plist(hour: int, minute: int, uv: str, project: Path, log_dir: Path) -> bytes:
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [uv, "run", "--no-config", "--directory", str(project),
                             "python", "scripts/sophtron_daily_refresh.py"],
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "WorkingDirectory": str(project),
        "EnvironmentVariables": {"PATH": f"{Path(uv).parent}:/usr/bin:/bin:/usr/sbin:/sbin"},
        "StandardOutPath": str(log_dir / "sophtron_refresh.launchd.log"),
        "StandardErrorPath": str(log_dir / "sophtron_refresh.launchd.log"),
        "RunAtLoad": False,
    })


def install(at: str) -> int:
    from aegis.config import ARTIFACTS_DIR

    hour, minute = (int(x) for x in at.split(":"))
    uv = shutil.which("uv")
    if not uv:
        print("Could not find `uv` on PATH.")
        return 1
    log_dir = ARTIFACTS_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", domain, str(PLIST)], check=False, capture_output=True)
    PLIST.write_bytes(build_plist(hour, minute, uv, PROJECT, log_dir))
    r = subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"launchctl bootstrap failed: {r.stderr.strip()}")
        return 1
    print(f"Installed: daily Sophtron refresh at {hour:02d}:{minute:02d} ({PLIST}).")
    print(f"Logs: {log_dir}. Remove with: scripts/sophtron_daily_refresh.py --uninstall")
    return 0


def uninstall() -> int:
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], check=False, capture_output=True)
    existed = PLIST.exists()
    PLIST.unlink(missing_ok=True)
    print("Uninstalled the daily Sophtron refresh." if existed else "Nothing to uninstall.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true", help="run daily via launchd")
    g.add_argument("--uninstall", action="store_true", help="remove the daily job")
    ap.add_argument("--at", default="08:00", help="time of day for --install, HH:MM (default 08:00)")
    args = ap.parse_args()
    if args.install:
        return install(args.at)
    if args.uninstall:
        return uninstall()
    return run_once()


if __name__ == "__main__":
    raise SystemExit(main())
