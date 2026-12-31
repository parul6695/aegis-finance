# Aegis: a private money assistant for Claude

**Ask where your money goes, and get told when something changes.** Aegis reads the bank and card statements
saved on your computer, breaks down your spending, and finds duplicate charges and subscription price
increases. It runs inside Claude and other AI assistants, or on its own in your browser.

**Why not just upload a statement to Claude?** For one question, you can. Aegis is for everything after that: you
save statements once, tested code does the totals, new problems are flagged once, and you can check its
accuracy and correct it. Your statement files stay on your computer, card numbers are masked, and no bank
login is needed.

**[Watch the 86-second tour](site/assets/demo.mp4)** (sample data, AI-generated voice). New here? Follow **[Getting started](docs/GETTING_STARTED.md)**.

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

For alerts on your phone, see [Getting started](docs/GETTING_STARTED.md).

### 5. Source code (developers)

```bash
git clone https://github.com/parul6695/aegis-finance.git && cd aegis-finance
uv sync
uv run python scripts/run_app.py --demo      # web app, sample data only
uv run aegis-alerts                          # check for new charges
uv run aegis-finance-mcp                     # the MCP server
uv run pytest                                # tests, no key needed
```

Settings go in `.env` in the project folder (`cp .env.example .env`).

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

- **Auto-import:** set `AEGIS_IMPORT_DIRS=~/Downloads` once. New bank statements saved there are
  recognized by their structure and copied into the statements folder on the next question.
- **Command:** `aegis-import ~/Downloads` previews; add `--yes` to import.
- **Drag and drop:** the "Add statements" tab in the web app: `uvx --from aegis-finance-mcp aegis-app`.
- **Live sync:** with Sophtron aggregator credentials, transactions are pulled automatically.
  Manage it with `scripts/sophtron_connect.py` (see and link connections),
  `scripts/run_sophtron.py --refresh` (re-pull, with bank verification) and
  `aegis-daily on` (daily refresh that notifies only when you need to act).

## For developers

- Works with zero config on a bundled sample. Every result is labeled `data_source`.
- `AEGIS_OFFLINE=1` never calls an LLM. `AEGIS_LLM_BASE_URL` points the optional fallback at a local model.
- Tool output is sanitized against prompt injection from merchant text (`aegis/safety.py`).
- Tests: `uv run --no-config pytest` (176 offline tests + accuracy gate, run in CI by `.github/workflows/ci.yml`).

See `CHANGELOG.md` for what changed in each release.

> Coming back to the code later? Start with **[`docs/understanding-aegis/`](docs/understanding-aegis/README.md)**:
> a step-by-step walkthrough, module guide, run book and the reasoning behind design choices.
> Changing computers? See **[Moving to another laptop](docs/NEW_LAPTOP.md)**.
>
> New to the code? Read **`ARCHITECTURE.md`** — a layered, execution-order guide to
> understanding the codebase (foundations → Phase 1 core → Phase 4 crew → trust layer).

## Get alerts

`aegis-alerts` checks your data and tells you about each new duplicate charge or subscription price
increase, once. To run it every day on a Mac, use the switch (from source, put `uv run --no-config` in front):

```bash
aegis-daily on       # or: aegis-daily on --at 07:30
aegis-daily off
aegis-daily          # is it on? when did it last work?
```

If the laptop is asleep, shut down or offline at that time, the check runs when it's back. If it keeps
failing, Aegis tells you. All modes and how to switch: **[Daily check](docs/DAILY_CHECK.md)**.

- **Linked cards** (your own Sophtron account): cards are refreshed first, so new posted charges are included.
- **Statement files:** checks whatever you have saved; set `AEGIS_IMPORT_DIRS=~/Downloads` to pick up new ones.
- **On your phone:** set `PUSHOVER_USER` and `PUSHOVER_TOKEN` in `.env`. The alert text (merchant and
  amounts) then goes through Pushover.

This is a daily check, not real-time fraud detection: a charge appears only after your bank posts it
and the feed picks it up, and only duplicates and price increases are flagged.

## Architecture at a glance

**One shared service layer grounds every interface.** Data flows from your statements
(or the live aggregator) through ingestion into `analysis.py`; the chat, the CrewAI crew,
and the MCP server are all thin adapters over the *same* three functions — so the grounding
logic is written once and never drifts between interfaces. A cross-cutting trust layer
(eval, cost/tracing, drift, feedback) wraps the whole thing.

```mermaid
flowchart LR
    subgraph SRC["Data sources (issuer-agnostic)"]
        CSV[CSV]
        PDF["PDF (LLM-structured)"]
        API["Aggregator API<br/>(Sophtron · HMAC)"]
    end
    CSV --> ING
    PDF --> ING
    API --> ING
    ING["ingestion<br/>redact → normalize → categorize<br/>(rules → classical-ML → LLM)"] --> A
    A["analysis.py<br/>get_transactions · spending_summary · scan_leaks"]
    A --> CH["Chat UI<br/>(Gradio + Chroma RAG)"]
    A --> CR["CrewAI crew<br/>analyst → critic → notifier<br/>+ deterministic guardrail"]
    A --> MC["MCP server<br/>aegis-finance-mcp"]
    MC --> HOST["Any MCP host<br/>(Cursor · Claude Desktop)"]
    subgraph TRUST["Trust layer (cross-cutting)"]
        EV["eval<br/>accuracy · groundedness · LLM-judge"]
        OB["observability<br/>cost · latency · traces"]
        DR["drift monitor"]
        FB["feedback loop → retrain"]
    end
    A -.-> TRUST
```

**The model answers through tools** that read `analysis.py`, so its figures come from real data
instead of memory. (It is instructed to do this; Aegis cannot check what your assistant writes.)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Chat / MCP host
    participant LLM as LLM (tool-calling)
    participant T as Tools (analysis.py)
    participant D as Data (live cards / sample)
    U->>UI: "How much did I spend on restaurants?"
    UI->>LLM: question + tool schema
    LLM->>T: spending_summary(days=90)
    T->>D: get_transactions() → categorize (cached)
    D-->>T: transactions
    T-->>LLM: {total, by_category:{Dining: …}}
    LLM-->>UI: answer citing the tool's numbers
    UI-->>U: grounded answer + which tools ran
```

**The feedback loop closes correct → learn → deploy** so the model is fixable by its user:

```mermaid
flowchart LR
    R["Review UI<br/>edit wrong category"] --> F["private/feedback.jsonl"]
    F --> G["promote → golden set<br/>private/golden_real.jsonl"]
    G --> RT["retrain classical model<br/>(measured before/after)"]
    RT --> M["new model live<br/>(AEGIS_USE_SKLEARN=1)"]
    M -.-> R
```

## Roadmap

| Phase | Scope | Status |
|-------|-------|--------|
| **1** | Ingestion + RAG + rule/LLM leak monitor + 1 notification + stubbed eval + tracing | ✅ done |
| **2a** | Real-data ingestion (`sources/`): issuer-agnostic CSV + PDF, PII redaction, merchant normalization, LLM header-mapping, LLM PDF-structuring, auto sign-detection, statement-labels-as-eval, automated aggregator-API pull (Sophtron live) | ✅ done |
| **3** | Streaming Gradio chat grounded in Chroma RAG + shared `analysis.py` service layer + frontier model bake-off | ✅ done |
| **4** | CrewAI multi-agent crew (analyst → critic → notifier) over the Phase-1 tools | ✅ done |
| **4.5** | Trust layer: metrics engine (groundedness, LLM-judge, cost/latency) + Gradio dashboard | ✅ done |
| **4.6** | Drift monitor: baseline-vs-latest regression gate + scheduled alert job | ✅ done |
| **6** | MCP server + client (agents call Aegis tools over stdio); packaged & installable as `aegis-finance-mcp` | ✅ done |
| **9** | Fine-tuning: dataset + classical-ML bake-off + OpenAI FT (deprecated) + QLoRA (Colab) | ✅ done |
| **10** | Feedback loop: correct → golden set → retrain → scored on unseen merchants → deploy or discard, plus a daily accuracy watch | ✅ done |
| 2b | Multi-modal receipts (vision) + Whisper audio + web enrichment ingestion | ⬜ |
| **v0.2** | Local-first release: statements folder, offline/local-LLM modes, prompt-injection hardening, `data_source` labels, Agent Skill, test suite + CI quality gate, packaging fixes | ✅ done |
| — | LLM-path evals (LLM-as-judge, groundedness) in CI with a budgeted API key | ⬜ |
| **v0.3** | MCP SDK 2.x (2026-07-28 protocol, read-only annotations, structured output, resources), OpenAI Responses API, strict JSON-schema outputs, OpenTelemetry GenAI tracing (opt-in, metadata only), CrewAI split into its own environment | ✅ done |

## Project layout

```
aegis-finance/
├── README.md · ARCHITECTURE.md   # docs (start with ARCHITECTURE.md)
├── pyproject.toml · LICENSE · requirements.txt · .env.example
├── data/                        # synthetic samples (safe to run against)
│   ├── sample_statement.csv · sample_card_statement.csv · sample_card_statement.pdf
│   └── finetune_{train,val,test}.jsonl   # generated fine-tuning splits
├── private/                     # git-ignored: your REAL statements, golden set, feedback
├── artifacts/                   # git-ignored: eval_history / llm_calls / traces / trained models
├── aegis/                       # the installable package (shipped as `aegis-finance-mcp`)
│   ├── analysis.py              # shared service layer (used by chat, MCP, crew, eval)
│   ├── config.py                # env + model config (cheap vs frontier routing)
│   ├── models.py                # Pydantic domain models
│   ├── ingestion/               # parser.py (CSV/PDF -> Transaction[]) + categorizer.py (rules→ML→LLM)
│   ├── safety.py · llm.py       # prompt-injection hygiene · the one seam for LLM calls
│   ├── app.py · upload.py       # unified web app + drag-and-drop statement import
│   ├── sources/                 # issuer-agnostic ingestion: csv/pdf/api + redact/normalize/mapper
│   │   ├── discovery.py         # auto-import from Downloads; the `aegis-import` command
│   │   └── sophtron_source.py   # live aggregator adapter (HMAC-signed, no files)
│   ├── rag/                     # store.py (numpy cosine) + chroma_store.py (Chroma vector store)
│   ├── monitor/leaks.py         # duplicate charges, subscription hikes, summary
│   ├── chat/                    # Phase 3: agent.py (grounded tool-loop) + app.py (Gradio chat)
│   ├── crew/                    # Phase 4: finance_crew.py + tools.py + guardrails.py + config/*.yaml
│   ├── mcp/                     # Phase 6: server.py (MCPServer, SDK 2.x, stdio) + client.py (agent)
│   ├── notify/notifier.py       # console + optional Pushover
│   ├── observability/           # tracing.py (@trace) + otel.py (OpenTelemetry GenAI) + cost.py
│   ├── dashboard/app.py         # Gradio observability dashboard (KPIs, trends, tables)
│   ├── eval/                    # run_eval, run_metrics, metrics, drift_monitor, frontier_bakeoff
│   ├── finetune/                # Phase 9: dataset, sklearn_model, bakeoff, openai_finetune, qlora_colab
│   └── feedback/                # Phase 10: store.py, retrain.py, review.py (correction loop)
├── docs/understanding-aegis/    # step-by-step guide to the code and the decisions behind it
├── skills/aegis-finance/        # Agent Skill for assistants
├── mcpb/                        # Claude Desktop extension (built by scripts/build_mcpb.py)
├── site/                        # landing page (GitHub Pages)
├── marketing/video/             # demo video and the pipeline that rebuilds it
├── tests/                       # offline test suite
└── scripts/                     # thin launchers (NOT shipped in the package)
    ├── run_app.py · build_mcpb.py · sophtron_connect.py
    ├── run_ingest.py · run_monitor.py · run_import.py · run_sophtron.py
    ├── run_chat.py · run_crew.py · run_dashboard.py · run_mcp_agent.py
    ├── run_bakeoff.py · run_frontier_bakeoff.py · run_finetune_openai.py
    └── run_drift_check.py · run_feedback.py · make_sample_pdf.py
```

## Quickstart

`aegis-finance` is its own `uv` project, so run commands from **inside** `aegis-finance`. Use
`--no-config` if your global uv config points at a private package mirror. The CrewAI demo
has its own environment (CrewAI requires `mcp<2`; see `crew-requirements.txt`):

```bash
cp .env.example .env    # or reuse the repo-level .env
uv sync --no-config     # installs the package (no CrewAI) into aegis-finance/.venv

# 1. Ingest the sample statement (parse, categorize, build RAG store)
uv run python scripts/run_ingest.py

# 2. Run the deterministic monitor (find leaks, send one notification)
uv run python scripts/run_monitor.py

# 3. Run the eval harness (categorization accuracy vs golden set)
uv run python aegis/eval/run_eval.py

# 4. Run the CrewAI multi-agent crew (analyst -> critic -> notifier), in its own env
uv run --no-config --no-project --with-requirements crew-requirements.txt python scripts/run_crew.py

# 5. Run the full metrics scorecard (accuracy + groundedness + LLM-judge + cost)
uv run python aegis/eval/run_metrics.py

# 6. Launch the observability dashboard (http://127.0.0.1:7860)
uv run python scripts/run_dashboard.py

# 7. Drift check (compare latest run to a rolling baseline; exits 1 on regression)
uv run python aegis/eval/drift_monitor.py

# 7b. Scheduled drift job: measure -> compare -> alert on regression
uv run python scripts/run_drift_check.py

# 8. Phase 9 — build the fine-tuning dataset (train/val/test)
uv run python aegis/finetune/dataset.py

# 8b. Train the classical-ML categorizer (no GPU/API; runs locally)
uv run python aegis/finetune/sklearn_model.py

# 8c. Bake-off: classical ML vs base LLM (+ fine-tuned LLM if available)
uv run python scripts/run_bakeoff.py

# 8d. OpenAI fine-tune (note: self-serve FT is deprecated for many orgs)
uv run python scripts/run_finetune_openai.py
# 8e. QLoRA open-model fine-tune -> run aegis/finetune/qlora_colab.py in Colab (needs GPU)

# 9. Phase 2a — import a real card/bank statement (CSV or PDF; auto-detected, issuer-agnostic)
uv run python scripts/run_import.py                            # bundled sample CSV
uv run python scripts/run_import.py data/sample_card_statement.pdf   # bundled sample PDF
uv run python scripts/run_import.py private/statement.csv     # your real CSV export
uv run python scripts/run_import.py private/statement.pdf     # your real PDF export
```

Everything runs offline with rule-based fallbacks if `OPENAI_API_KEY` is not set,
so you can see the flow before spending a cent.

### Using your own data — any issuer, CSV or PDF (Phase 2a)

`sources/` turns Aegis from a demo into something useful on **your** money. It's
**issuer-agnostic** — no card/bank names appear anywhere in the code. The format is
auto-detected by file extension (`load_source()`), and per-file quirks (column names,
sign convention) are resolved automatically. Export a statement from any institution,
save it into `private/` (git-ignored, so real data never gets committed), then:

```bash
uv run python scripts/run_import.py private/statement.csv
uv run python scripts/run_import.py private/statement.pdf
```

Every row flows through **redact** (card/account numbers → `****1234`, applied *before* any
LLM call) → **normalize** (drop `SQ *`, store #, city/state, phone) → **categorize**.

How each format is parsed, and why it maps to course skills:

- **CSV** → `csv_mapper.py` maps arbitrary headers to our schema via an alias table first,
  and only calls an LLM for the leftovers ("rules when they work, LLM for the long tail").
  The sign convention (purchases positive vs negative) is **auto-detected** so spending is
  always positive. If the file ships its own category column, the importer scores our
  categorizer against those labels for free — a real-world eval set (**7/7 = 100%** on the sample).
- **PDF** → `pdf_source.py` extracts text with `pdfplumber`, redacts it, then an LLM turns the
  messy statement into structured `Transaction` JSON (the "meeting-minutes-from-audio"
  pattern applied to statements). Offline, a regex fallback parses common line formats.

> To regenerate the synthetic sample PDF:
> `uv run --with reportlab python scripts/make_sample_pdf.py`

### Removing the manual download/upload step (automated pull)

Statement files are the default: no bank login, nothing shared with a third party. If you prefer
automatic sync and accept a third party handling your bank data, the alternative is an
**aggregator / open-banking API** (Plaid, Teller, MX, Finicity, etc.): you link an account
once via a hosted OAuth flow, and the provider streams **already-structured,
already-categorized** transactions — no CSV/PDF, no parsing, no files.

`aegis/sources/api_source.py` implements this as `ApiStatementSource` — deliberately
**provider-agnostic**: inject a `fetch()` that returns the provider's transaction dicts plus a
`field_map`, and it yields Aegis `Transaction`s through the same redact + normalize pipeline.
It runs today with zero credentials via `demo_fetch`:

```python
from aegis.sources import ApiStatementSource
from aegis.sources.api_source import demo_fetch

txns = ApiStatementSource(demo_fetch).load()   # swap demo_fetch for a real provider fetch()
```

How the two compare:

| | Manual CSV/PDF | Aggregator API pull |
|---|---|---|
| Who sees your bank data | only your computer | the aggregator too |
| Data at rest | statement files on your disk | none in Aegis: API → memory → redaction |
| Credential | you handle the file | revocable, read-only OAuth token (never the bank password) |
| Freshness | manual, monthly | on-demand / scheduled sync |
| Categories | sometimes | usually included (LLM categorization becomes fallback/enrichment) |
| Effort | recurring human step | one-time link, then automatic |

Wiring a specific provider is a thin adapter: implement a `fetch()` that calls the provider's
"sync transactions" endpoint (e.g. Plaid `/transactions/sync`) and pass it to
`ApiStatementSource`. Everything downstream — categorize, monitor, crew, dashboard — is unchanged.

### Live provider: Sophtron (implemented)

`aegis/sources/sophtron_source.py` is a real adapter for the [Sophtron](https://sophtron.com)
aggregator. It signs requests with HMAC-SHA256 (their scheme), walks
**User → linked institution → account → transactions**, and yields Aegis `Transaction`s via
`ApiStatementSource` (same redact + normalize path). Credit-card purchases (`Type=DEBIT`) are
kept as positive spend; payments/refunds (`Type=CREDIT`) are forced negative so they never count
as spend or trip the leak detectors.

```bash
# .env: SOPHTRON_USER_ID=... , SOPHTRON_ACCESS_KEY=...  (link cards via Sophtron's widget)
uv run python scripts/run_sophtron.py            # credit cards, last 90 days
uv run python scripts/run_sophtron.py --days 60 --all   # every linked account
```

The script pulls live transactions (no files), reports a **PII check** (should be 0),
scores the categorizer **against Sophtron's own category labels** (free ground-truth eval),
runs the leak scan, and prints a per-card **balance / due-date / spend** "before you pay" summary.
Duplicate institution links of the same card are deduped so transactions aren't double-counted.

## MCP layer — agents calling Aegis tools (Phase 6)

Aegis ships an **MCP server** (`aegis/mcp/server.py`, MCP SDK 2.x `MCPServer` over stdio) that exposes its live
data + deterministic detectors as tools — `list_accounts`, `spending_summary`, `scan_for_leaks`,
`get_transactions` — pulling real Sophtron data (or the bundled sample when no creds). An **MCP
client agent** (`aegis/mcp/client.py`) spawns the server, discovers the tools, and runs a
grounded tool-calling loop so the model answers only from tool output:

```bash
uv run python -m aegis.mcp.server                                       # run the server standalone (stdio)
uv run python scripts/run_mcp_agent.py "Should I pay my statement now?" # agent uses the MCP tools
```

Example: for "should I pay now?" the agent autonomously calls `list_accounts` (balances +
days-until-due), `scan_for_leaks` (disputes to resolve first), and `spending_summary`, then
recommends what to pay and what to dispute — every figure traceable to a tool call. Credit-card
balance semantics are encoded in the tool (a negative balance is a *credit*, `amount_owed` never
drops below 0), so the agent won't misread an overpaid card as "overdue".

### Use Aegis in Cursor / Claude Desktop

The server ships as a console script (`aegis-finance-mcp`), so any MCP host can run it locally over stdio.
Add this to your host's MCP config (Cursor: `.cursor/mcp.json`; Claude Desktop: its config file),
supplying **your own** credentials — the server runs on your machine. Your assistant's model sees the tool results it asks for:

```json
{
  "mcpServers": {
    "aegis-finance": {
      "command": "uvx",
      "args": ["aegis-finance-mcp"],
      "env": {
        "OPENAI_API_KEY": "sk-...",
        "SOPHTRON_USER_ID": "...",
        "SOPHTRON_ACCESS_KEY": "..."
      }
    }
  }
}
```

All three keys are optional. Without `SOPHTRON_*` keys it reads your statement files, or the
bundled sample if there are none, so anyone can try it safely. Because it's
local stdio and each user brings their own keys, Aegis never holds anyone else's credentials — the
right trust model for a finance tool. (During development, point `command`/`args` at
`uv run python -m aegis.mcp.server` instead of `uvx`.)

## Chat — ask anything about your money (Phase 3)

A streaming Gradio chat grounded in your real transactions. The model answers **only** via tools:
semantic transaction search (**Chroma** vector store, `aegis/rag/chroma_store.py`), a complete
by-category **spending summary**, the **leak detectors**, and **account balances/due dates** —
all from the shared `aegis/analysis.py` service layer (the same code the MCP server uses).

```bash
uv run python scripts/run_chat.py     # Gradio chat @ http://127.0.0.1:7860
```

It shows which tools it called (transparency), then streams a grounded answer. Examples on the
sample data: *"How much did I spend on restaurants?"* → Dining **$58.83** (the full category
total); *"Any price increases?"* → Spotify, $10.99 → $12.99. Semantic search also matches
merchants by meaning, so "coffee" can find a café whose name never says "coffee". The model is
instructed to use tool results and never to invent numbers.

## Frontier model bake-off (cost vs accuracy)

`aegis/eval/frontier_bakeoff.py` scores several models on the categorizer task against the golden
set — **accuracy, latency, tokens, and ~cost** — so you can *pick the best model for the job*. It
goes through the gateway when `AEGIS_GATEWAY_API_KEY` is set (one key for OpenAI, Anthropic, Google
and open-weight models), else your `OPENAI_API_KEY`; choose models with `AEGIS_FRONTIER_MODELS`
(verified IDs in `.env.example`). Requests run in parallel and results are saved to
`artifacts/frontier_bakeoff.json`. Per-token
prices are pulled live from OpenRouter's **public** price list (no key needed), with a small
built-in fallback table if it's unreachable.

```bash
uv run python -m aegis.eval.frontier_bakeoff data/finetune_test.jsonl    # 75 synthetic rows
uv run python -m aegis.eval.frontier_bakeoff private/golden_real.jsonl     # real strings: sent to every compared provider
```

Latest run (2026-12-10, 75 synthetic rows, OpenAI direct): `gpt-6-luna` **99%** for $0.0013,
`gpt-4o` 99% for $0.0116, `gpt-6.1-terra` 99%, `gpt-6.2-sol` 97%, the old default `gpt-4o-mini`
93%; rules + classical ML 100% at $0. That run chose `gpt-6-luna` as the cheap model. Full
method and the grounded-chat check are in `ARCHITECTURE.md` ("How the defaults were chosen").

## Metrics reference (observability dashboard)

The dashboard (`aegis/dashboard/app.py`) reads three artifacts —
`eval_history.jsonl` (one row per `run_metrics`), `llm_calls.jsonl` (one row per
LLM/embedding call), and `traces.jsonl` (one span per `@trace` function) — and
surfaces the following. Each answers a specific "how do you measure success?"
question.

### KPI tiles

| Metric | Why it matters | How it's calculated | Source |
|---|---|---|---|
| **Categorization accuracy** | Core model-quality signal; the CI regression gate. | `correct / total` predictions vs the labeled golden set. | `eval/run_eval.py`, `eval/run_metrics._accuracy` |
| **Groundedness** | Trust: catches invented or derived figures in Aegis's own leak summary (not in what your assistant writes). **Deterministic**. | Fraction of `$` amounts in the summary that match a finding's `monthly_impact`, an evidence amount, or the total. | `eval/metrics.groundedness_score` |
| **LLM-judge (faithfulness)** | Catches subtle quality/faithfulness issues a rule can't. Note: the judge is itself an LLM and can be wrong — use alongside groundedness, not instead of it. | Frontier model rates the summary 1–5 vs the ground-truth facts. | `eval/metrics.llm_judge_summary` |
| **Savings found** | Business impact / user value. | Sum of `monthly_impact` across all findings. | `monitor/leaks.find_leaks` |
| **Cost / run** | Unit economics of one end-to-end run. | Sum of `cost_usd` for the LLM calls made during that run (snapshot delta). | `observability/cost`, `eval/run_metrics` |
| **Total spend to date** | Cumulative budget monitoring. | Sum of `cost_usd` across all logged calls. | `observability/cost.total_spend` |
| **Latency** | UX + a drift signal (rising latency = degradation). | Wall-clock ms of the metrics run. | `eval/run_metrics` |
| **ROI (savings ÷ cost)** | The single number a non-technical stakeholder cares about. | `savings_found / cost_per_run`. | `dashboard/app.kpi_markdown` |

### Per-call cost (`cost_usd`)
`cost_usd = (prompt_tokens × input_rate + completion_tokens × output_rate) / 1e6`,
using the per-model rates in `PRICING` (`observability/cost.py`), extendable with
`AEGIS_MODEL_PRICES`. Roles: `gpt-6-luna` (cheap: categorization, PDF and CSV), `gpt-6.1-terra`
(smart: chat and summaries), `gpt-6.2-sol` (judge). Calls to a model with no known price are flagged
as unpriced, and costed from their stored tokens once a price is added.

### Trend charts
- **Quality over time** — accuracy & groundedness per run (0–1). A downward slope
  is drift; this is the substrate for the D3 drift monitor.
- **Cost per run** — spots creeping token/cost growth over time.

### Tables
- **Recent LLM calls** — per-call model, tokens, and cost (audit trail for ROI).
- **Recent traces** — per-function name, ok/error, and latency (debugging + SLAs).

### Drift monitor (`aegis/eval/drift_monitor.py`)
Compares the latest run to a rolling **baseline** (mean of the prior
`BASELINE_WINDOW=5` runs), so it catches both single-run cliffs and slow creep.
Hard breaches (`fail`) exit non-zero to gate a scheduled/CI job; `warn` is
informational. Default thresholds:

| Check | Rule | Severity |
|---|---|---|
| accuracy | may drop at most 5 pts vs baseline | fail |
| groundedness | must stay ≥ 95% | fail |
| judge_score | must stay ≥ 4/5 | fail |
| cost/run | may rise at most +50% vs baseline | fail |
| latency | may rise at most +100% vs baseline | warn |

Run `scripts/run_drift_check.py` as the scheduled job: it measures, compares, and
sends a notification on any hard regression.

## Phase 9 — model spectrum & fine-tuning bake-off

Aegis's categorizer is the testbed for the **rules → classical ML → LLM →
fine-tuned LLM** spectrum. All paths train on the same dataset
(`aegis/finetune/dataset.py`) and are scored on the same held-out test set.

| Path | Trains here? | Notes |
|---|---|---|
| Rules | n/a | `categorizer._RULES` — deterministic, free, but brittle to new merchants |
| **Classical ML** (TF-IDF + LogReg) | ✅ yes | `finetune/sklearn_model.py` — no GPU/API, $0, sub-ms |
| Base LLM (`gpt-4o-mini`) | n/a (zero-shot) | strong generalization to unseen merchants |
| OpenAI fine-tune | ⚠️ deprecated | `finetune/openai_finetune.py` — self-serve FT wound down for many orgs |
| QLoRA open model | GPU/Colab | `finetune/qlora_colab.py` — you own the weights |

**Example bake-off (held-out set):**

| model | accuracy | latency | cost |
|---|---|---|---|
| classical ML (TF-IDF+LR) | 100% | ~12 ms | $0 |
| base LLM (gpt-4o-mini) | 94% | ~550 ms | ~$0.0006 |

> Honest caveat : the classical model scores so high
> partly because test merchants overlap with training merchants (new noise, same
> names). It wins on *seen* merchants; the LLM generalizes zero-shot to *unseen*
> ones. The real lesson: **for a narrow, high-volume task, don't default to an LLM —
> a classical model can be more accurate, ~40x faster, and free.** That is the
> "rules vs classical ML vs LLM vs fine-tuning" decision, backed by real numbers.

## Phase 10 — the feedback loop (correct → golden set → retrain)

A model is only trustworthy if it can be *corrected*. Aegis closes the loop:

1. **Capture** — `scripts/run_feedback.py` opens a review UI (`http://127.0.0.1:7861`)
   listing recent transactions with the predicted category in an editable **corrected**
   column. Fix the wrong ones and **Save** — each correction is appended to
   `private/feedback.jsonl` (git-ignored; it's your real data).
2. **Promote** — corrections are folded into the human-verified golden set
   (`private/golden_real.jsonl`, deduped by description), so the eval truth grows from
   real usage instead of staying static.
3. **Retrain** — `aegis/feedback/retrain.py` retrains the classical-ML categorizer on the synthetic
   base plus your corrections, and answers two separate questions:
   - *Is it better in general?* Accuracy on **held-out** labelled transactions only: merchants that
     appear in no correction. Fewer than 10 of those and it says "not measured yet".
   - *Did it take the corrections?* A count, not an accuracy, because it trained on them.

   A new model that does worse on the held-out examples than the current one is **discarded**.

4. **Deploy** — set `AEGIS_USE_SKLEARN=1` and the categorizer routes its non-rule path
   through the retrained model, so the next import uses what it just learned. Correct →
   retrain → used in production, all from one loop.

5. **Watch** — corrections stay in the private golden set as test cases. The daily job re-scores them
   (`aegis/eval/accuracy_watch.py`) and alerts once if accuracy falls more than 5 points below its recent best.
   The LLM step is left out, so the check is free and sends nothing anywhere.

> **An earlier version got this wrong.** It scored the retrained model on a set that included the
> corrected items, so part of any gain was memory. A reader's question on LinkedIn exposed it. The
> figure it produced has been removed from these docs.