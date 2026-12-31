# aegis-finance-mcp

**Ask where your money goes, and get told when something changes.** Aegis reads the bank and card statements
saved on your computer, breaks down your spending, and finds duplicate charges and subscription price
increases. It runs inside Claude and other AI assistants, or on its own in your browser.

**Why not just upload a statement to Claude?** For one question, you can. Aegis is for everything after that: you
save statements once, tested code does the totals, new problems are flagged once, and you can check its
accuracy and correct it. Your statement files stay on your computer, card numbers are masked, and no bank
login is needed.

[Website and 86-second demo](https://parul6695.github.io/aegis-finance/) · [Setup guide](https://github.com/parul6695/aegis-finance/blob/main/docs/GETTING_STARTED.md) · [Source code](https://github.com/parul6695/aegis-finance)

## Choose how to use it

| Way | Setup | OpenAI key | Best for |
|---|---|---|---|
| **1. Claude Desktop** | Two downloads. No code | Not needed | Most people |
| **2. Claude Code, Cursor or another MCP assistant** | One command or setting | Not needed | People who already use one |
| **3. Web app in your browser** | One command | Needed for its chat only | Using Aegis without Claude |
| **4. Alerts** | One command to check now; the daily schedule needs the source code and a Mac | Not needed | Catching new charges |
| **5. Source code** | Clone the repo | Optional | Developers |

Every way starts with built-in **sample data**, clearly labelled, so you can try it before adding a statement.
Ways 2 to 5 use [uv](https://docs.astral.sh/uv/getting-started/installation/), a free tool that downloads and runs
Aegis for you. You don't need to install Python.

### 1. Claude Desktop (no code, no key)

1. Install the **[Claude Desktop app](https://claude.ai/download)** and sign in.
2. **[Download the Aegis extension](https://github.com/parul6695/aegis-finance/releases/latest/download/aegis-finance.mcpb)** and double-click it. Keep **Downloads** as the statements folder and
   leave the OpenAI key empty.
3. In a new chat, ask: *"Use Aegis: where does my money go?"* You'll see a sample answer.
4. Save a CSV statement from your bank's website in Downloads, and ask again for your own numbers.
   There is nothing to upload to Claude.

### 2. Claude Code, Cursor or another assistant (no key)

Claude Code:

```bash
claude mcp add aegis -e AEGIS_IMPORT_DIRS=~/Downloads -- uvx aegis-finance-mcp
```

Cursor and others, in the MCP settings file:

```json
{ "mcpServers": { "aegis": { "command": "uvx", "args": ["aegis-finance-mcp"],
  "env": { "AEGIS_IMPORT_DIRS": "~/Downloads" } } } }
```

### 3. Web app (no Claude)

```bash
uvx --from aegis-finance-mcp aegis-app
```

It opens http://127.0.0.1:7870 on your own computer, with a chat, a dashboard, a page to fix categories, and
drag-and-drop for statements. Everything except the chat and AI scoring works without a key.

### 4. Alerts (no key)

```bash
uvx --from aegis-finance-mcp aegis-alerts
```

It reports each new duplicate charge or subscription price increase once. To check every day on a Mac:

```bash
uv tool install aegis-finance-mcp     # once
aegis-daily on                        # every day at 08:00, or: aegis-daily on --at 07:30
aegis-daily off
aegis-daily                           # is it on? when did it last work?
```

For alerts on your phone, see [Getting started](https://github.com/parul6695/aegis-finance/blob/main/docs/GETTING_STARTED.md).

### Settings for ways 3 and 4

These two read settings from the file `~/.aegis/.env`. Create it once:

```bash
mkdir -p ~/.aegis
echo 'AEGIS_IMPORT_DIRS=~/Downloads' >> ~/.aegis/.env     # find statements in Downloads
echo 'OPENAI_API_KEY=your-key' >> ~/.aegis/.env           # optional
```

## With or without an OpenAI key

In Claude, **your Claude account writes the answers and Aegis does the math with regular code**, so no key is
needed. If you add your own key, OpenAI charges your account, and Aegis uses it for this:

| | Without a key | With a key |
|---|---|---|
| Questions in Claude, totals, duplicates, price increases, alerts | Yes | Yes |
| Shops Aegis doesn't recognize | Filed under "Other" | Sorted by AI (`gpt-6-luna`) |
| PDF statements | Simple reading; may miss rows, so prefer CSV | Read by AI (`gpt-6-luna`) |
| CSV files with unusual column names | May not be read | Matched by AI (`gpt-6-luna`) |
| Chat in the web app | No | Yes (`gpt-6.1-terra`) |

Prefer a local model? Set `AEGIS_LLM_BASE_URL` to any OpenAI-compatible server, such as Ollama.

## What it doesn't do

- It checks when you ask, or once a day. It is **not real-time and not fraud detection**.
- There is no phone app or online version: it runs on your computer. Alerts can reach your phone.
- Windows should work but is untested. The daily schedule is Mac only.

## Adding statements

- **Automatic:** with `AEGIS_IMPORT_DIRS=~/Downloads`, new statements in Downloads are picked up on your next question.
- **By command:** `uvx --from aegis-finance-mcp aegis-import ~/Downloads` shows what it found; add `--yes` to import.
- **By hand:** copy files into `~/.aegis/statements/`.

Files are recognized by their contents, not their names, and are copied, never moved. Overlapping statements
are counted once.

**To update:** run `uvx aegis-finance-mcp@latest` once, or download the Claude Desktop extension again.

## For developers: MCP tools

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

- [Setup guide](https://github.com/parul6695/aegis-finance/blob/main/docs/GETTING_STARTED.md)
- [Architecture and source code](https://github.com/parul6695/aegis-finance)
- [Report a problem](https://github.com/parul6695/aegis-finance/issues)

MIT licensed.
