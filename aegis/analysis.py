"""Shared finance-analysis service layer.

One place that loads accounts + transactions (live Sophtron, or the bundled sample
when no creds), categorizes, and runs the detectors — with in-process caching so the
slow LLM categorizer runs once per window. Both the MCP server (`aegis.mcp.server`)
and the chat agent (`aegis.chat`) call these, so behavior is identical everywhere.
"""
from __future__ import annotations

import functools
import logging
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from aegis.config import DEMO_SAMPLE, IMPORT_DIRS, PUBLIC_DEMO, SAMPLE_STATEMENT, STATEMENTS_DIR, has_sophtron
from aegis.ingestion.categorizer import categorize
from aegis.models import Transaction
from aegis.monitor.leaks import find_leaks

log = logging.getLogger(__name__)

# Single source of truth for the analysis window, so every tool/caller agrees.
DEFAULT_DAYS = 90

_TXN_CACHE: dict[int, list[Transaction]] = {}
_ACCT_CACHE: list[dict] | None = None
# Fingerprint of the statement files the cache was built from: a new, changed or removed
# file invalidates it, so a long-running MCP server sees statements as soon as they land.
_FILES_SEEN: tuple | None = None
# Not 0: time.monotonic() counts from startup, so 0 would mean "just now" on a computer that
# has only just started, and new statements would be ignored.
_NEVER = float("-inf")
_LAST_IMPORT = _NEVER
IMPORT_EVERY_S = 30.0  # at most one scan of the import folders per 30 s
# Things the user should know about: a folder that can't be opened, a file that can't be read.
_IMPORT_PROBLEM: str | None = None
_FILE_PROBLEMS: list[str] = []

# Assistants call several tools at once. One request at a time reads the data, and it sees one
# state throughout: otherwise a statement landing mid-request could label sample numbers as real.
_LOCK = threading.RLock()
_depth = 0


@contextmanager
def snapshot():
    """Hold the data still for one request: import new statements first, then don't look again."""
    global _depth
    with _LOCK:
        if _depth == 0:
            sync_imports()
        _depth += 1
        try:
            yield
        finally:
            _depth -= 1


def _in_snapshot(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with snapshot():
            return fn(*args, **kwargs)
    return wrapper


def short_path(p) -> str:
    """~/Downloads rather than /Users/<name>/Downloads: tool results go to the assistant."""
    return str(p).replace(str(Path.home()), "~")


def statements_folder() -> str:
    """The folder a user should save statements in."""
    return short_path((IMPORT_DIRS or [STATEMENTS_DIR])[0])


def get_accounts() -> list[dict]:
    """Linked accounts (deduped), or [] when no aggregator creds are configured."""
    global _ACCT_CACHE
    if _ACCT_CACHE is not None:
        return _ACCT_CACHE
    if has_sophtron():
        from aegis.sources.sophtron_source import list_accounts

        # Dedup by the STABLE account number (a card linked under multiple logins
        # keeps the same number even if its display name differs between syncs),
        # falling back to name only when no number is available. Keep the freshest
        # link. This prevents the same physical card being pulled twice -> the
        # "every transaction shows up twice" bug.
        seen: dict[str, dict] = {}
        for a in list_accounts():
            ident = a.get("account_number") or a.get("name")
            key = f"{ident}|{a.get('type', '')}"
            if key not in seen or str(a.get("last_updated") or "") > str(seen[key].get("last_updated") or ""):
                seen[key] = a
        _ACCT_CACHE = list(seen.values())
    else:
        _ACCT_CACHE = []
    return _ACCT_CACHE


def sync_imports(force: bool = False) -> list[dict]:
    """Copy newly downloaded statements from AEGIS_IMPORT_DIRS (opt-in), throttled."""
    global _LAST_IMPORT, _IMPORT_PROBLEM
    if _depth:
        return []
    if not IMPORT_DIRS or PUBLIC_DEMO or DEMO_SAMPLE:
        return []
    now = time.monotonic()
    if not force and now - _LAST_IMPORT < IMPORT_EVERY_S:
        return []
    _LAST_IMPORT = now
    from aegis.sources.discovery import import_statements

    _IMPORT_PROBLEM = None
    try:
        for d in IMPORT_DIRS:
            if d.is_dir():
                next(d.iterdir(), None)  # raises when macOS privacy settings block the folder
        return [r for r in import_statements(IMPORT_DIRS, STATEMENTS_DIR) if r["status"] == "imported"]
    except OSError as exc:
        where = short_path(getattr(exc, "filename", None) or IMPORT_DIRS[0])
        _IMPORT_PROBLEM = (f"Aegis can't open {where}. On a Mac, allow it in System Settings, Privacy & Security, "
                           "Files and Folders, then restart the assistant app.")
        return []


def statement_files() -> list:
    """The user's exported statements (CSV/PDF) in STATEMENTS_DIR, oldest name first."""
    if DEMO_SAMPLE:
        return []  # demo mode: never read (or reveal the names of) real statement files
    sync_imports()
    if not STATEMENTS_DIR.is_dir():
        return []
    return sorted(p for p in STATEMENTS_DIR.iterdir() if p.suffix.lower() in (".csv", ".pdf"))


def _fingerprint(files: list) -> tuple:
    out = []
    for p in files:
        try:
            st = p.stat()
            out.append((p.name, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return tuple(out)


@_in_snapshot
def data_source() -> str:
    """Where transactions come from: 'aggregator' > 'statements' > 'sample'.

    Surfaced in tool output so the assistant never presents sample data as yours.
    """
    if has_sophtron():
        return "aggregator"
    if statement_files():
        return "statements"
    return "sample"


def _dedupe(txns: list[tuple[int, Transaction]]) -> list[Transaction]:
    """Drop rows that appear in more than one statement file (overlapping exports).

    Same-file repeats are kept: a genuine double charge inside one statement is exactly
    what the duplicate-charge detector must still see.
    """
    first_file: dict[tuple, int] = {}
    out = []
    for fidx, t in txns:
        key = (t.date, t.description, t.amount)
        owner = first_file.setdefault(key, fidx)
        if owner == fidx:
            out.append(t)
    return out


@_in_snapshot
def get_transactions(days: int = DEFAULT_DAYS) -> list[Transaction]:
    """Categorized transactions for the window (aggregator > your statements > sample). Cached.

    Note: `days` filters the aggregator pull; statement files and the sample are returned
    whole (exports already cover a fixed period).
    """
    global _FILES_SEEN
    seen = _fingerprint(statement_files())
    if seen != _FILES_SEEN:
        _TXN_CACHE.clear()
        _FILES_SEEN = seen
    if days in _TXN_CACHE:
        return _TXN_CACHE[days]
    src = data_source()
    if src == "aggregator":
        from aegis.sources.sophtron_source import SophtronSource

        ids = [a["account_id"] for a in get_accounts() if a.get("type") == "Credit_Card"]
        txns = SophtronSource(account_ids=ids or None, days=days).load()
    else:
        from aegis.sources import load_source

        if src == "statements":
            tagged = []
            _FILE_PROBLEMS.clear()
            for i, f in enumerate(statement_files()):
                try:
                    tagged += [(i, t) for t in load_source(f).load()]
                except Exception as exc:  # noqa: BLE001 - one bad file must not hide the others
                    log.warning("could not read %s: %r", f.name, exc)
                    _FILE_PROBLEMS.append(f"Could not read the statement {f.name}; its charges are missing.")
            txns = _dedupe(tagged)
        else:
            txns = load_source(SAMPLE_STATEMENT).load()
    categorize(txns)
    _TXN_CACHE[days] = txns
    return txns


STALE_AFTER_DAYS = 14


def _parse_date(s: str):
    """Transaction dates come as ISO (aggregator) or MM/DD/YYYY, MM/DD/YY (exports)."""
    s = (s or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def freshness(txns: list[Transaction], days: int) -> dict:
    """Latest transaction date + a plain-language warning when the data looks stale.

    Silence is the dangerous failure here: an aggregator feed that stopped syncing returns
    "no spending", which reads as good news. So when the feed is quiet, say so.
    """
    dates = [d for d in (_parse_date(t.date) for t in txns) if d]
    latest = max(dates) if dates else None
    out: dict = {"latest_transaction_date": latest.isoformat() if latest else None, "data_warning": None}
    src = data_source()
    problems = [p for p in (_IMPORT_PROBLEM, *(_FILE_PROBLEMS if src == "statements" else [])) if p]
    out["data_warning"] = " ".join(problems) or None
    if src == "sample":
        return out
    age = (datetime.now(UTC).date() - latest).days if latest else None
    if latest is None and txns:
        return out  # PDF statements often print dates without a year: age unknown, not old
    if latest is None or age > STALE_AFTER_DAYS:
        where = ("the bank feed (aggregator) may have stopped syncing; refresh or re-link the "
                 "account" if src == "aggregator" else
                 "download a newer statement from your bank")
        when = f"the newest transaction is from {latest.isoformat()} ({age} days ago)" if latest \
            else f"there are no transactions in the last {days} days"
        out["data_warning"] = " ".join([*problems, f"Data may be out of date: {when}; {where}."])
    return out


def days_until(due: str | None) -> int | None:
    if not due:
        return None
    try:
        d = datetime.fromisoformat(due.replace("Z", "+00:00")).date()
        return (d - datetime.now(UTC).date()).days
    except ValueError:
        return None


def balance_status(balance, acct_type: str) -> tuple[float | None, str]:
    """(amount owed, status). Credit card: positive balance = owed, negative = a credit.

    Deposit accounts (checking, savings) owe nothing: amount owed is None, never the balance
    (a live test showed an assistant could otherwise add a checking balance up as debt).
    """
    b = float(balance or 0)
    if "credit" in (acct_type or "").lower():
        if b < 0:
            return 0.0, f"credit balance of ${abs(b):.2f} (nothing owed; you're in credit)"
        if b == 0:
            return 0.0, "nothing owed"
        return b, f"${b:.2f} owed"
    return None, f"${b:.2f} available (deposit account; nothing owed)"


_GENERIC_NAMES = {"", "account", "(account)", "credit card", "card"}


def accounts_view() -> list[dict]:
    """Accounts enriched with amount_owed, status, and days_until_due."""
    out = []
    today = datetime.now(UTC).date()
    for a in get_accounts():
        owed, status = balance_status(a.get("balance"), a.get("type", ""))
        name, bank = str(a.get("name") or ""), a.get("bank")
        # Some institutions name a card just "Account"; prefix the bank so it is recognizable.
        if name.strip().lower() in _GENERIC_NAMES and bank:
            kind = a.get("type", "").replace("_", " ").lower() or "account"
            name = bank if kind.split()[-1] in bank.lower() else f"{bank} {kind}"
        updated = _parse_date(str(a.get("last_updated") or ""))
        age = (today - updated).days if updated else None
        warning = None
        if age is None or age > STALE_AFTER_DAYS:
            warning = (f"Account data last updated {updated.isoformat()} ({age} days ago); refresh the "
                       "bank connection" if updated else "No update date from the aggregator")
        out.append(
            {
                "name": name,
                "bank": bank,
                "type": a["type"],
                "balance": a.get("balance"),
                "amount_owed": round(owed, 2) if owed is not None else None,
                "status": status,
                "due_date": (a["due_date"] or "")[:10] if a.get("due_date") else None,
                # Only meaningful when something is owed: a paid card's old due date is noise.
                "days_until_due": days_until(a.get("due_date")) if owed else None,
                "last_updated": updated.isoformat() if updated else None,
                "data_warning": warning,
            }
        )
    return out


@_in_snapshot
def spending_summary(days: int = DEFAULT_DAYS) -> dict:
    txns = get_transactions(days)
    by_cat: dict[str, float] = {}
    total = 0.0
    for t in txns:
        if t.amount > 0:
            by_cat[t.category or "Other"] = by_cat.get(t.category or "Other", 0.0) + t.amount
            total += t.amount
    ranked = dict(sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True))
    return {
        **freshness(txns, days),
        "data_source": data_source(),
        "window_days": days,
        "transactions": len(txns),
        "total_spend": round(total, 2),
        "by_category": {k: round(v, 2) for k, v in ranked.items()},
    }


@_in_snapshot
def scan_leaks(days: int = DEFAULT_DAYS) -> dict:
    txns = get_transactions(days)
    findings = find_leaks(txns)
    return {
        **freshness(txns, days),
        "data_source": data_source(),
        "findings": [f.model_dump() for f in findings],
        "total_monthly_impact": round(sum(f.monthly_impact for f in findings), 2),
    }


def reset_cache() -> None:
    """Force the next call to re-pull (e.g. after new data lands)."""
    global _ACCT_CACHE, _FILES_SEEN, _LAST_IMPORT
    _ACCT_CACHE = None
    _FILES_SEEN = None
    _LAST_IMPORT = _NEVER
    _TXN_CACHE.clear()
