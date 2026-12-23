"""Phase 1 monitor pipeline: load -> categorize -> find leaks -> notify.

Uses the shared analysis layer, so it runs on your REAL linked accounts (Sophtron)
first and falls back to the bundled sample only when no credentials are configured.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis import analysis  # noqa: E402
from aegis.config import has_sophtron  # noqa: E402
from aegis.monitor.leaks import find_leaks, summarize  # noqa: E402
from aegis.notify.notifier import notify  # noqa: E402


def main() -> None:
    source = "live accounts" if has_sophtron() else "sample data"
    txns = analysis.get_transactions(90)  # categorized; real cards first, sample fallback
    print(f"Analyzing {len(txns)} transactions from {source} ...")
    findings = find_leaks(txns)
    message = summarize(findings)
    total = sum(f.monthly_impact for f in findings)
    notify(f"Aegis found {len(findings)} things (~${total:.2f}/mo)", message)


if __name__ == "__main__":
    main()
