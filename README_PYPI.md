# aegis-finance-mcp

**Aegis: a private finance guardian for the AI assistant you already use.**

Aegis is a local-first [MCP](https://modelcontextprotocol.io) server that reads your bank
and card statements **on your own machine**, finds money leaks (duplicate charges,
subscription price hikes), summarizes spending, and tracks balances and due dates. Plug it
into Claude, Cursor, or any MCP host and ask questions in plain English. Answers are
based on tools that read your real data. No bank login needed.

- **Local-first:** your statement files are read on your computer. With no API key, Aegis sends
  nothing; your assistant sees only the results it asks for.
- **Works offline:** the core tools need no API key at all (`AEGIS_OFFLINE=1` guarantees it).
- **Grounded:** the assistant answers through tools, and each finding lists the transactions behind it.
- **Injection-hardened:** merchant text is treated as untrusted data and sanitized before it
  reaches your assistant.

## Easiest: Claude Desktop (no coding)

1. Install the **[Claude Desktop app](https://claude.ai/download)** and sign in.
2. **[Download the Aegis extension](https://github.com/parul6695/aegis-finance/releases/latest/download/aegis-finance.mcpb)**. (It is on GitHub. The "Release files" on
   PyPI are for developers.)
3. Double-click the downloaded `aegis-finance.mcpb`. Keep **Downloads** as the statements folder; the
   OpenAI key is optional.
4. Ask Claude: *"Use Aegis: where does my money go?"* You'll see a sample answer.
5. For your own numbers, save a CSV or PDF statement from your bank's website in Downloads and ask again.

If the file won't open, or for daily alerts, see
**[Getting started](https://github.com/parul6695/aegis-finance/blob/main/docs/GETTING_STARTED.md)**.

## Quick start for developers (2 minutes)

**1. Add Aegis to your MCP host** (Claude Desktop, Cursor, Claude Code, …):

```json
{
  "mcpServers": {
    "aegis": { "command": "uvx", "args": ["aegis-finance-mcp"] }
  }
}
```

**2. Try it on demo data.** Ask: *"Scan my transactions for money leaks."*
With nothing configured, Aegis uses a bundled synthetic sample and labels results
`data_source: "sample"`.

**3. Use your real data.** Download CSV or PDF statements from your bank's website, then pick
one way in:

- **Automatic:** add `"env": {"AEGIS_IMPORT_DIRS": "~/Downloads"}` to the server's MCP config.
  New statements in your Downloads folder are recognized and picked up on your next question.
- **Command:** `uvx --from aegis-finance-mcp aegis-import ~/Downloads --yes`
- **By hand:** copy them into `~/.aegis/statements/`

Files are recognized by their contents (dates, descriptions, amounts), never by name, and are
copied, never moved. Then ask: *"Should I pay my statement now, or dispute anything first?"* Overlapping exports
are de-duplicated automatically. Card and account numbers are redacted on ingest.

## Tools

| Tool | What it does |
|---|---|
| `spending_summary` | Total spend and a full by-category breakdown |
| `scan_for_leaks` | Duplicate charges and subscription price increases, with monthly $ impact |
| `get_transactions` | Categorized transactions, filterable by category |
| `list_accounts` | Balances, amount owed, due dates (aggregator only) |

All tools are marked **read-only** and return **typed structured output**. Spending and leak
results include `latest_transaction_date` and a `data_warning` when the data is more than 14
days old, so an assistant never mistakes a stale feed for "no spending". The server speaks
the current MCP protocol (2026-07-28) and still works with hosts on the older handshake.

| Resource | What it holds |
|---|---|
| `aegis://data-source` | Where your data comes from right now, which statement files, privacy mode |
| `aegis://categories` | The category names the tools use |

An **Agent Skill** (`skills/aegis-finance/SKILL.md` in the repo) teaches skills-compatible
assistants how to use these tools well.

## Configuration (all optional)

| Variable | Purpose |
|---|---|
| `AEGIS_STATEMENTS_DIR` | Where your exported statements live (default `~/.aegis/statements`) |
| `AEGIS_IMPORT_DIRS` | Folders to watch for new statements, e.g. `~/Downloads` (off unless set) |
| `AEGIS_HOME` | Where Aegis keeps logs, models, and private data (default `~/.aegis`) |
| `AEGIS_OFFLINE=1` | Never call any LLM: rules + classical ML only |
| `AEGIS_LLM_BASE_URL` | Use a local model for the optional LLM fallback, e.g. Ollama at `http://localhost:11434/v1` |
| `OPENAI_API_KEY` | Optional cloud LLM fallback for categorizing unknown merchants, reading PDF statements and mapping unfamiliar CSV columns (card numbers are masked first). Text sent this way goes to OpenAI |
| `SOPHTRON_USER_ID`, `SOPHTRON_ACCESS_KEY` | Optional live account aggregation instead of statement files |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional OpenTelemetry tracing (e.g. Langfuse). Install `aegis-finance-mcp[otel]`. Spans carry models, tokens and cost only, never your transactions |

**Privacy note:** Aegis itself sends nothing anywhere unless you configure a cloud LLM or
aggregator. Your MCP host's model does see the tool results you ask for. For a fully
on-device setup, pair Aegis with a local model and `AEGIS_OFFLINE=1`.

Aegis describes your spending. It does not provide financial, tax, or investment advice.

## Learn more

Architecture, evaluation stack, and roadmap:
<https://github.com/parul6695/aegis-finance>

MIT licensed.
