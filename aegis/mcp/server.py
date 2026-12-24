"""Aegis MCP server — exposes the user's finance data + detectors as MCP tools.

Run standalone (stdio):
    uv run python -m aegis.mcp.server        # or: uvx aegis-finance-mcp

Built on MCP Python SDK 2.x (`MCPServer`), which speaks the 2026-07-28 protocol and still
serves hosts that use the older `initialize` handshake.

Tools (all read-only, with typed structured output):
    list_accounts        -> balances, amount owed, due dates, days-until-due
    spending_summary     -> total spend + by-category breakdown for a window
    scan_for_leaks       -> deterministic findings (duplicates, price hikes)
    get_transactions     -> recent categorized transactions (for grounding)

Resources:
    aegis://data-source  -> where the data comes from, which files, privacy mode
    aegis://categories   -> the fixed category list the tools use

All logic lives in `aegis.analysis` (shared with the chat agent); this module is a thin
MCP wrapper. Data comes from (in order): the Sophtron aggregator when configured, your
exported statements in AEGIS_STATEMENTS_DIR (default ~/.aegis/statements), else the bundled
sample. Everything runs locally; every result is sanitized against prompt injection
(aegis.safety) before it leaves.
"""
import importlib.metadata
import json
import logging
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from aegis import analysis, config
from aegis.analysis import DEFAULT_DAYS
from aegis.models import CATEGORIES, Finding
from aegis.safety import UNTRUSTED_NOTE, sanitize

# Keep stdio clean: silence per-call HTTP + framework chatter (it's not the agent's output).
for _n in ("httpx", "httpx2", "openai", "mcp", "mcp.server.lowlevel.server"):
    logging.getLogger(_n).setLevel(logging.WARNING)

def _version() -> str:
    """Package version; in the Claude Desktop bundle, the bundle manifest's version."""
    try:
        return importlib.metadata.version("aegis-finance-mcp")
    except importlib.metadata.PackageNotFoundError:
        manifest = Path(__file__).resolve().parents[2] / "manifest.json"
        try:
            return json.loads(manifest.read_text()).get("version", "dev")
        except (OSError, ValueError):
            return "dev"  # a bare source tree


_VERSION = _version()

def _sample_note() -> str | None:
    """On sample data: what to tell a new user, naming the actual folder. None otherwise."""
    if analysis.data_source() != "sample":
        return None
    if config.DEMO_SAMPLE:
        return "Sample data (demo mode). Answer with these figures, labelled as a sample."
    return ("Sample data. Show these figures first as an example, labelled as a sample. Then say: to see your "
            f"own, save a CSV or PDF statement from your bank's website in {analysis.statements_folder()} and ask again. "
            "No uploading, pasting or bank login needed.")


mcp = MCPServer(
    "aegis-finance",
    title="Aegis finance analyst",
    version=_VERSION,
    instructions=(
        "Aegis exposes the user's personal finance data as read-only tools. Ground every "
        "number you state in a tool result. For any question about the user's money, use the tools "
        "first, even if no statement was added yet: they then return a built-in sample. Check "
        "`data_source`: if it is 'sample', still answer with the sample figures, clearly labelled as "
        "a sample and not the user's, then pass on the result's `note` about adding their own "
        f"statement. Statements are read from this folder: {analysis.statements_folder()}. Name it when the "
        "user asks where to put files. If a result has `data_warning`, tell the user "
        "before anything else: an empty or old result may mean the feed stopped updating, "
        "not that nothing was spent. " + UNTRUSTED_NOTE
    ),
)

# Every tool only reads the user's own data: nothing is written, sent, or paid.
# open_world_hint=False: tools operate on a closed dataset (the user's statements), not
# on arbitrary external content the model is browsing.
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


# --- Structured output models (they become each tool's advertised output schema) ---------

class Account(BaseModel):
    name: str
    bank: str | None = None
    type: str
    balance: float | None = None
    amount_owed: float | None = Field(
        default=None,
        description="What to pay on a credit card; never below 0 (a negative card balance is a credit). "
                    "None for checking/savings: a deposit balance is money you have, not debt.")
    status: str
    due_date: str | None = None
    days_until_due: int | None = Field(default=None, description="Only set when something is owed; "
                                       "negative means the due date has passed")
    last_updated: str | None = Field(default=None, description="When the aggregator last refreshed this account")
    data_warning: str | None = Field(default=None, description="Set when this account's data looks stale")


class AccountList(BaseModel):
    data_source: str
    accounts: list[Account]
    note: str | None = None
    data_warning: str | None = Field(default=None, description="Set when any account looks stale; tell the user first")


class SpendingSummary(BaseModel):
    data_source: str
    latest_transaction_date: str | None = Field(default=None, description="Newest transaction in the data")
    data_warning: str | None = Field(default=None, description="Set when the data looks stale; tell the user first")
    window_days: int
    transactions: int
    note: str | None = Field(default=None, description="Set on sample data: how to present it, and what to do next")
    total_spend: float = Field(description="Sum of charges; credits/refunds excluded")
    by_category: dict[str, float] = Field(description="Complete breakdown, largest first")


class LeakScan(BaseModel):
    data_source: str
    latest_transaction_date: str | None = None
    data_warning: str | None = Field(default=None, description="Set when the data looks stale; tell the user first")
    note: str | None = Field(default=None, description="Set on sample data: how to present it, and what to do next")
    findings: list[Finding]
    total_monthly_impact: float


class TransactionRow(BaseModel):
    date: str
    description: str
    amount: float
    category: str | None = None


class TransactionList(BaseModel):
    data_source: str
    data_warning: str | None = Field(default=None, description="Set when something is wrong with the data; tell the user first")
    note: str | None = Field(default=None, description="Set on sample data: how to present it, and what to do next")
    transactions: list[TransactionRow]


def _clean(model: type[BaseModel], data: dict) -> BaseModel:
    """Sanitize every string (injection hygiene), then validate into the output model."""
    return model.model_validate(sanitize(data))


# --- Tools ---------------------------------------------------------------------------------

@mcp.tool(title="List accounts", annotations=READ_ONLY)
def list_accounts() -> AccountList:
    """List the user's linked accounts with balance, amount owed, due date, and days until due.
    Note: for credit cards a NEGATIVE balance is a credit (nothing is owed). Use `amount_owed`
    (never below 0) to decide what to pay; a negative `days_until_due` means the date has passed."""
    view = analysis.accounts_view()
    note = None if view else (
        "No linked bank accounts, so balances and due dates are not available. Spending and "
        "leak questions do not need them: they work from statement files. If data_source is "
        "'sample', the user can see their own data by saving a CSV or PDF statement from their "
        "bank's website into the folder Aegis reads. No bank login is needed."
    )
    stale = [a["name"] for a in view if a.get("data_warning")]
    warning = f"Some account data may be out of date: {', '.join(stale)}." if stale else None
    return _clean(AccountList, {"data_source": analysis.data_source(), "accounts": view, "note": note,
                                "data_warning": warning})


@mcp.tool(title="Spending summary", annotations=READ_ONLY)
def spending_summary(days: int = DEFAULT_DAYS) -> SpendingSummary:
    """Where the user's money goes: total spend and a by-category breakdown over the last `days` days.
    Works straight away: before the user adds a statement it returns a labelled sample.
    Credits/refunds (negative amounts) are excluded from spend."""
    with analysis.snapshot():
        return _clean(SpendingSummary, {**analysis.spending_summary(days), "note": _sample_note()})


@mcp.tool(title="Scan for money leaks", annotations=READ_ONLY)
def scan_for_leaks(days: int = DEFAULT_DAYS) -> LeakScan:
    """Run deterministic detectors (duplicate charges, subscription price hikes) over
    the last `days` days. Returns findings with title, detail, and monthly_impact.
    These are grounded facts — prefer them over guessing."""
    with analysis.snapshot():
        return _clean(LeakScan, {**analysis.scan_leaks(days), "note": _sample_note()})


@mcp.tool(title="Get transactions", annotations=READ_ONLY)
def get_transactions(days: int = DEFAULT_DAYS, category: str = "", limit: int = 20) -> TransactionList:
    """Recent categorized transactions, optionally filtered by category (e.g. 'Dining').
    Use to verify or ground a claim before stating it. Returns up to `limit` rows."""
    with analysis.snapshot():
        txns = analysis.get_transactions(days)
        warning = analysis.freshness(txns, days)["data_warning"]
        if category:
            txns = [t for t in txns if (t.category or "").lower() == category.lower()]
        rows = [{"date": t.date, "description": t.description, "amount": t.amount, "category": t.category}
                for t in txns[: max(0, limit)]]
        return _clean(TransactionList, {"data_source": analysis.data_source(), "note": _sample_note(), "transactions": rows,
                                        "data_warning": warning})


# --- Resources -----------------------------------------------------------------------------

@mcp.resource("aegis://data-source", name="data-source", title="Data source and privacy mode",
              mime_type="application/json")
def data_source_resource() -> dict:
    """Where Aegis's data comes from right now, and whether any LLM may be called."""
    llm = "off" if config.OFFLINE else ("local endpoint" if config.LLM_BASE_URL else
                                        ("cloud" if config.has_openai() else "none configured"))
    # Only file names come from outside Aegis (anyone can name a download), so only they
    # are sanitized; config paths are ours and must not be truncated by the 80-char cap.
    return {
        "data_source": analysis.data_source(),
        "statements_dir": str(analysis.STATEMENTS_DIR),
        "statement_files": sanitize([p.name for p in analysis.statement_files()]),
        "llm_fallback": llm,
        "auto_import_from": [str(p) for p in config.IMPORT_DIRS],
        "how_to_add_your_data": (
            "Download CSV or PDF statements from your bank. With auto_import_from set "
            "(AEGIS_IMPORT_DIRS, e.g. ~/Downloads) they are picked up automatically; otherwise "
            "put them in statements_dir or run `aegis-import --yes`."
        ),
    }


@mcp.resource("aegis://categories", name="categories", title="Spending categories",
              mime_type="application/json")
def categories_resource() -> list[str]:
    """The fixed category names used by spending_summary and get_transactions."""
    return list(CATEGORIES)


def main() -> None:
    """Console-script entry point (see [project.scripts] in pyproject.toml).

    Lets anyone launch the server with `uvx aegis-finance-mcp` after installing, in
    addition to `python -m aegis.mcp.server`.
    """
    mcp.run()


if __name__ == "__main__":
    main()
