# 2. Module guide: what every part is for

Paths are relative to the project folder. `aegis/` is the installable package (published as
`aegis-finance-mcp`); `scripts/` are launchers that are not shipped.

## The package, `aegis/`

| Path | Purpose |
|---|---|
| `config.py` | Settings, paths, model roles, API choice, privacy modes |
| `models.py` | Shared Pydantic models: `Transaction`, `Finding`, the ten `CATEGORIES` |
| `analysis.py` | **The single service layer.** Data source choice, import sync, cache, spending summary, leak scan, accounts view, freshness |
| `safety.py` | Prompt-injection hygiene for any text that leaves Aegis |
| `llm.py` | The one seam for every LLM call (compatibility rules, Responses API, tracing) |
| `upload.py` | Drag-and-drop statement import for the web app |
| `app.py` | The unified web app (`aegis-app`): Ask Aegis, Observability, Review & correct, Add statements |
| `sample_data/` | The bundled synthetic statement (ships in the wheel) |
| `sources/` | Getting transactions in — see below |
| `ingestion/categorizer.py` | Rules → classical ML → LLM categorization |
| `monitor/leaks.py` | Deterministic detectors: duplicates, subscription price hikes; optional LLM summary |
| `monitor/alerts.py` | `aegis-alerts`: sends each new finding once |
| `monitor/daily.py` | `aegis-daily`: the daily check and its on/off switch |
| `mcp/server.py` | **The product surface:** the MCP server |
| `mcp/client.py` | A demo MCP client agent (see the comparison below) |
| `chat/agent.py`, `chat/app.py` | The built-in web chat and its Gradio UI |
| `crew/` | CrewAI demo: analyst → critic → notifier, with a deterministic total guardrail. Runs in its own environment |
| `rag/` | Vector search over transactions for the web chat (Chroma, OpenAI embeddings) |
| `eval/` | `run_eval.py` (accuracy gate), `metrics.py` (groundedness, judge), `run_metrics.py`, `accuracy_watch.py` (daily check), `drift_monitor.py`, `frontier_bakeoff.py` (model comparison) |
| `feedback/` | `store.py`, `review.py` (UI), `retrain.py` (scored on held-out merchants; a worse model is discarded) |
| `finetune/` | Dataset building, classical model, OpenAI fine-tune (reference only), QLoRA notebook |
| `observability/` | `cost.py`, `tracing.py`, `otel.py` |
| `dashboard/app.py` | Quality and cost dashboard |
| `notify/notifier.py` | Console + optional Pushover notifications |

### `aegis/sources/`

| File | Purpose |
|---|---|
| `__init__.py` | `load_source(path)` picks the CSV or PDF parser by extension |
| `csv_source.py`, `csv_mapper.py` | CSV parsing, column mapping, sign detection |
| `pdf_source.py` | PDF text extraction and structuring |
| `redact.py`, `normalize.py` | Card-number masking, merchant cleanup |
| `discovery.py` | Recognize statement files by structure; `import_statements()`; the `aegis-import` command |
| `sophtron_source.py` | Sophtron API client: accounts, transactions, refresh/job/MFA calls, bank names |
| `sophtron_refresh.py` | Runs one Sophtron refresh job to completion, answering bank challenges via a `Prompter` |
| `api_source.py`, `base.py` | Shared source plumbing |

## Scripts, `scripts/`

| Script | What it runs |
|---|---|
| `run_app.py` | The unified web app (port 7870; `--share` for a temporary public link) |
| `build_mcpb.py` | Builds the Claude Desktop extension into `dist/` |
| `run_mcp_agent.py` | The demo MCP agent with one question |
| `run_import.py`, `run_ingest.py`, `run_monitor.py` | Single-step pipelines for debugging |
| `run_sophtron.py` | Live bank data: summary, `--connections`, `--refresh`, `--all`, `--days` |
| `sophtron_connect.py` | Local page to see connections and use Sophtron's widget |
| `sophtron_daily_refresh.py` | Old name for `aegis-daily`, kept so older daily jobs keep running |
| `run_crew.py` | The CrewAI crew (needs its own environment) |
| `run_chat.py`, `run_dashboard.py`, `run_feedback.py` | Each UI on its own |
| `run_bakeoff.py`, `run_frontier_bakeoff.py`, `run_finetune_openai.py`, `run_drift_check.py` | Model and quality experiments |

## Around the code

| Folder | Purpose |
|---|---|
| `mcpb/` | Source of the Claude Desktop extension: manifest, launcher, lean dependencies |
| `skills/aegis-finance/` | Agent Skill that teaches assistants how to use the tools |
| `site/` | Landing page and privacy policy, deployed to GitHub Pages |
| `marketing/video/` | Demo video: `pipeline/` records, narrates and assembles it |

---

## Look-alike files that do different jobs

### `chat/agent.py` vs `mcp/client.py`

Both are "an LLM that answers money questions by calling tools", but they reach the tools
differently and serve different purposes.

**`chat/agent.py` — the built-in chat (Aegis as its own app).** The LLM calls Aegis's Python
functions directly, in the same process:

```
You (browser) → Gradio UI → chat/agent.py → LLM
                                  ↓ tool call
                         analysis.py functions (in-process)
```

**`mcp/client.py` — the MCP demo agent (Aegis as a tool for other assistants).** It starts
the MCP server as a separate program and talks to it over the MCP protocol, exactly as Claude
Desktop or Cursor would:

```
You (terminal) → mcp/client.py → LLM
                       ↓ tool call over MCP (stdio)
                 aegis-finance-mcp server process → analysis.py
```

| | `chat/agent.py` | `mcp/client.py` |
|---|---|---|
| Role | Product UI: the "Ask Aegis" tab and the demo Space | Test and demo client proving the MCP server works with any LLM agent |
| How it reaches tools | Direct Python calls | MCP: launch server, `list_tools`, `call_tool` |
| Tools | Its own: `search_transactions` (semantic search), `spending_summary`, `scan_for_leaks`, `list_accounts` | Whatever the server exposes: `list_accounts`, `spending_summary`, `scan_for_leaks`, `get_transactions` |
| Conversation | Multi-turn, with Gradio history (flattened to text) | One question, one answer |
| Output | Streams the answer, shows "🔧 tool" status lines | Prints the final answer |
| Injection hygiene | Sanitizes tool output itself (`_dispatch`) | Receives output already sanitized by the server |
| Cost logging | Routing calls and the streamed answer | Each routing call |
| Run with | `scripts/run_app.py` (tab 1) or `scripts/run_chat.py` | `scripts/run_mcp_agent.py "question"` |

Why both: `chat/agent.py` is how Aegis works on its own; `mcp/client.py` is a minimal stand-in
for Claude Desktop — if it works over MCP, any MCP host will. Known cleanup for later: the two
share a near-identical tool loop that could move into one helper in `llm.py`.

### `tracing.py` vs `otel.py`

`tracing.py` is the `@trace` decorator on pipeline steps (writes `artifacts/traces.jsonl`
locally and opens a span). `otel.py` is the OpenTelemetry setup plus a span around every LLM
call, with GenAI attributes. Together: LLM spans nest under the pipeline step that made them.

### `run_sophtron.py --refresh` vs `aegis-daily` vs `sophtron_connect.py`

| | Who answers bank verification | When to use |
|---|---|---|
| `run_sophtron.py --refresh` | You, in the terminal | A bank asked for verification, or a feed is stale |
| `aegis-daily` | Nobody: stops and notifies you instead | Every day, automatically |
| `sophtron_connect.py` | You, inside Sophtron's widget in the browser | Linking a new bank, or refreshing in a browser |
