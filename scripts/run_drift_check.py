"""Scheduled drift check: measure -> compare -> alert.

Mirrors a cron/CI job: run a fresh metrics evaluation, append it to history, then
run the drift monitor. On a hard regression it notifies the user and exits 1 so a
scheduler/CI marks the run failed.

    uv run python scripts/run_drift_check.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.eval.drift_monitor import check_drift, print_report  # noqa: E402
from aegis.eval.run_metrics import run as run_metrics  # noqa: E402
from aegis.notify.notifier import notify  # noqa: E402


def main() -> None:
    run_metrics()
    result = check_drift()
    print_report(result)

    if result["status"] == "fail":
        fails = [c for c in result["checks"] if c["status"] == "fail"]
        msg = "; ".join(f"{c['metric']}: {c['reason']}" for c in fails)
        notify("Aegis DRIFT ALERT", f"Quality regression detected — {msg}")
        sys.exit(1)


if __name__ == "__main__":
    main()
