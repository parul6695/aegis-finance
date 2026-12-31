"""Money alerts: tell the user about each new duplicate charge or price increase, once.

    aegis-alerts            # check now; quiet when there is nothing new
    aegis-alerts --all      # include findings already sent

Works on whatever data source is active (linked accounts, statement files or the sample).
The message is built from the detectors' own facts, so no LLM is involved. Delivery is
notify(): console, plus Pushover when PUSHOVER_USER / PUSHOVER_TOKEN are set.
`aegis-daily on` runs this check every day (daily.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json

from aegis import analysis
from aegis.config import MODEL_DIR
from aegis.models import Finding
from aegis.monitor.leaks import find_leaks
from aegis.notify.notifier import notify
from aegis.safety import sanitize_text

# In demo mode MODEL_DIR is artifacts/demo, so a demo never marks a real finding as sent.
# Only hashes are stored, never merchants or amounts.
SEEN_FILE = MODEL_DIR / "alerts_seen.json"


def _key(f: Finding) -> str:
    return hashlib.sha256(f"{f.kind}|{f.title}|{f.detail}".encode()).hexdigest()[:16]


def _seen() -> set[str]:
    try:
        return set(json.loads(SEEN_FILE.read_text()))
    except (OSError, ValueError):
        return set()


def message(findings: list[Finding]) -> tuple[str, str]:
    n = len(findings)
    title = f"Aegis: {n} new charge{'s' if n != 1 else ''} to check"
    return title, "\n".join(f"• {sanitize_text(f.title)}. {sanitize_text(f.detail, 200)}" for f in findings)


def check(days: int = analysis.DEFAULT_DAYS, resend: bool = False) -> list[Finding]:
    """Alert on findings not sent before; returns them. A failed delivery is retried next time."""
    seen = _seen()
    new = [f for f in find_leaks(analysis.get_transactions(days)) if resend or _key(f) not in seen]
    if new and notify(*message(new)):
        SEEN_FILE.write_text(json.dumps(sorted(seen | {_key(f) for f in new})))
    return new


def unsent(findings: list[Finding]) -> bool:
    """True when a delivery failed, so these findings are still waiting to be sent."""
    seen = _seen()
    return any(_key(f) not in seen for f in findings)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aegis-alerts", description="Alert once about each new money leak.")
    ap.add_argument("--all", action="store_true", help="send every current finding, even if sent before")
    if not check(resend=ap.parse_args(argv).all):
        print("Nothing new to report.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
