# Aegis — Architecture & Code Reading Guide

A guide to understanding the codebase, in the order that makes it click. The
principle: **follow execution order, and understand Phase 1 before Phase 4** —
the CrewAI crew is just a team wrapped around the deterministic Phase-1 functions.

For run commands, see `README.md`.
For a step-by-step walkthrough and the reasoning behind design choices, see
`docs/understanding-aegis/`.

---

## Current state (v0.3.4, updated 2026-12-30)

**Read this section first.** It is the single snapshot of what Aegis does today, how it fits
together, which models it uses, and what's next. The reading guide further down explains the
code layer by layer.

### What Aegis is

**Aegis is a private money assistant for Claude and other AI assistants.** It is local-first and ships as
an MCP server (`aegis-finance-mcp` on PyPI) plus an Agent Skill. It reads your bank and card
statements on your own machine, categorizes transactions, finds money leaks (duplicate
charges, subscription price increases), summarizes spending, and reports balances and due
dates. Assistants are instructed to answer from its tools, and each finding lists the
transactions behind it.

### What it does in v0.3

| Capability | How | Where |
|---|---|---|
| **Ingest your data locally** | CSV/PDF statements dropped in a folder, or a live aggregator pull. Card and account numbers are redacted on ingest. Overlapping exports are de-duplicated; a real double charge inside one statement is kept. | `sources/`, `analysis.py` |
| **Get statements in without a chore** | Opt-in auto-import from folders such as `~/Downloads` (`AEGIS_IMPORT_DIRS`), the `aegis-import` command, or drag-and-drop in the app. Recognized by structure, never by file name; copied, never moved; imported once by content hash. A running server notices new files without a restart. | `sources/discovery.py`, `upload.py` |
| **Demo safely** | `AEGIS_DEMO_SAMPLE=1` (`run_app.py --demo`, or the `aegis-demo` MCP registration) forces the bundled sample: live sync, statements and imports ignored, file names hidden, a sample-only search index. | `config.py`, `analysis.py`, `rag/chroma_store.py` |
| **Keep live bank data live** | Sophtron tooling: `run_sophtron.py --connections` (linked banks by name), `--refresh` (re-pull, bank verification answered in the terminal), `sophtron_connect.py` (local page with Sophtron's widget to link or refresh), `aegis-daily on` (daily job that notifies only when action is needed). Every result carries `latest_transaction_date` and a `data_warning` when data is over 14 days old, so a stalled feed never reads as "no spending". | `sources/sophtron_*.py`, `scripts/` |
| **Pick a data source automatically** | Aggregator (Sophtron) → your statements folder → bundled sample. Every result reports `data_source`, so demo data is never presented as yours. | `analysis.data_source()` |
| **Categorize** | Keyword rules → classical ML (TF-IDF + logistic regression, retrained from your corrections) → optional LLM fallback. | `ingestion/categorizer.py`, `finetune/sklearn_model.py` |
| **Find money leaks** | Deterministic detectors: duplicate charges, subscription price hikes, with monthly $ impact. | `monitor/leaks.py` |
| **Alert on new findings** | `aegis-alerts` sends each new duplicate charge or price increase once (console, optional Pushover). `aegis-daily on` / `off` controls a launchd job that runs it after refreshing linked cards. The job wakes hourly, checks once a day, retries when offline and reports repeated failures. | `monitor/alerts.py`, `monitor/daily.py` |
| **Expose tools to any assistant** | MCP SDK 2.x over stdio, speaking the 2026-07-28 protocol (older 2025-11-25 hosts still work). Tools are marked read-only and return typed structured output; resources `aegis://data-source` and `aegis://categories`. Tools: `spending_summary`, `scan_for_leaks`, `get_transactions`, `list_accounts`. | `mcp/server.py`, `skills/aegis-finance/SKILL.md` |
| **Defend against prompt injection** | Merchant text is untrusted: invisible/bidi characters stripped, length-capped, instruction-like text replaced with a visible flag. Applied to MCP, chat, and CrewAI tool output. | `safety.py` |
| **Privacy modes** | `AEGIS_OFFLINE=1` never calls an LLM. `AEGIS_LLM_BASE_URL` sends the optional fallback to a local model (e.g. Ollama). | `config.py` |
| **Other interfaces** | Gradio chat with RAG, CrewAI crew (analyst → critic → notifier; its own environment because CrewAI requires `mcp<2`, telemetry off), observability dashboard, feedback-review UI, public-demo mode (sample data only). | `chat/`, `crew/`, `dashboard/`, `feedback/`, `space_app.py` |
| **Tool-calling LLM API** | OpenAI's Responses API when talking to OpenAI directly (reasoning stays on during tool calls); Chat Completions for local/gateway endpoints. Strict JSON-schema output for categorize / PDF / CSV, with automatic fallback. | `chat/agent.py`, `mcp/client.py`, `llm.py` |
| **Tracing** | OpenTelemetry GenAI spans for every LLM call, nested under pipeline steps. Opt-in OTLP export (e.g. Langfuse); metadata only, never prompts or transaction text. | `observability/otel.py` |
| **Trust layer** | Cost/latency/trace logging, groundedness + LLM-judge metrics, drift gate, feedback → retrain loop measured on held-out data, daily accuracy watch. | `observability/`, `eval/`, `feedback/` |
| **Quality gate** | 176 offline tests (categorizer, detectors, analysis, MCP over the real protocol, injection, model plumbing, Responses API path, tracing incl. a no-content-leak check), a separate CrewAI job, plus an accuracy gate, run in CI on every change. CI also blocks private package mirrors in `uv.lock`. | `tests/`, `.github/workflows/ci.yml` |

Where data lives: everything Aegis writes goes to `AEGIS_HOME`. Installed: `~/.aegis`
(statements in `~/.aegis/statements/`). Source checkout: this folder, with statements in the
git-ignored `private/statements/`.

### Architecture

```mermaid
flowchart LR
    subgraph SRC["Data sources (priority order)"]
        AGG["1 · Aggregator API<br/>(Sophtron, optional)"]
        ST["2 · Your statements<br/>~/.aegis/statements/*.csv|pdf"]
        SM["3 · Bundled sample<br/>(aegis/sample_data)"]
    end
    AGG --> ING
    ST --> ING
    SM --> ING
    ING["Ingestion<br/>redact PII → normalize → de-dupe"] --> CAT
    CAT["Categorize<br/>rules → classical ML → LLM (optional)"]
    LLM{{"LLM fallback<br/>cloud · local (Ollama) · off"}} -.-> CAT
    CAT --> A["analysis.py<br/>spending_summary · scan_leaks · get_transactions<br/>+ data_source label"]
    A --> SAFE["safety.py<br/>sanitize untrusted text"]
    SAFE --> MCP["MCP server<br/>aegis-finance-mcp (stdio)"]
    SAFE --> CHAT["Gradio chat + RAG"]
    SAFE --> CREW["CrewAI crew"]
    SKILL["Agent Skill<br/>SKILL.md"] -.guides.-> HOST
    MCP --> HOST["Your assistant<br/>Claude · Cursor · any MCP host"]
    subgraph TRUST["Trust layer"]
        EV["evals + CI gate"]
        OB["cost · latency · traces"]
        FB["feedback → retrain"]
    end
    A -.-> TRUST
    FB -.-> CAT
```

Everything left of the MCP server runs on your machine. Aegis sends data out only when you
configure a cloud LLM or the aggregator. The assistant's model does see the tool results it
asks for, so for a fully on-device setup, pair Aegis with a local host model and
`AEGIS_OFFLINE=1`.

### Models in use, and whether they are current

_Models last reviewed: 2026-12-11, by measurement (below)._

| Purpose | Model (setting) | Used by | Status |
|---|---|---|---|
| Main categorization | Keyword rules + TF-IDF/logistic regression | `categorizer.py` | ✅ Not an LLM, so it doesn't age. 100% on the synthetic test split at 0.15 ms and $0 |
| Unknown merchants, PDF statements, CSV header mapping | **`gpt-6-luna`** (`AEGIS_CHEAP_MODEL`) | `categorizer.py`, `pdf_source.py`, `csv_mapper.py` | ✅ Current cheap tier. Won the bake-off (99% vs 93% for the old `gpt-4o-mini`); all three JSON paths verified live |
| Chat answers, leak summaries, MCP demo client | **`gpt-6.1-terra`** (`AEGIS_SMART_MODEL`) | `chat/agent.py`, `monitor/leaks.py`, `mcp/client.py` | ✅ Current mid tier, via the Responses API. Answered every grounded-chat check correctly; cheaper than `gpt-4o` |
| LLM judge (eval) | **`gpt-6.2-sol`** (`AEGIS_JUDGE_MODEL`) | `eval/metrics.py` | ✅ Different, stronger model than SMART, so no self-grading. Scored a faithful summary 5/5 and an invented one 1/5 |
| CrewAI agents | `openai/gpt-4o-mini` (`AEGIS_CREW_MODEL`) | `crew/finance_crew.py` | ⚠️ Deliberately pinned: CrewAI can't turn reasoning off, which GPT-6 models require for tool calls |
| Embeddings for semantic search | `text-embedding-3-small` (`AEGIS_EMBED_MODEL`) | `rag/` | ✅ Still OpenAI's newest embedding model. Cloud-only |
| OpenAI fine-tuning base | `gpt-4o-mini-2024-07-18` | `finetune/openai_finetune.py` | ❌ Kept for reference; OpenAI disabled self-serve fine-tuning (403) |
| QLoRA fine-tuning | `meta-llama/Llama-3.2-1B-Instruct` | `finetune/qlora_colab.py` | ❌ 2024; rerun on a current small open model |
| Cross-provider comparison list | `gpt-6-luna`, `gpt-4o-mini`, `claude-haiku-5.5`, `gemini-3.5-flash-lite`, `qwen4-35b-a3b`, `mistral-small-2603` (`AEGIS_FRONTIER_MODELS`) | `eval/frontier_bakeoff.py` | ⏳ IDs verified on OpenRouter; not yet run (the gateway account has no credits) |

### How the defaults were chosen (2026-12-10)

**Categorization bake-off**: 75 synthetic transactions (`data/finetune_test.jsonl`), one
model call each, run directly against OpenAI. Reproduce with
`uv run --no-config python -m aegis.eval.frontier_bakeoff data/finetune_test.jsonl`.

| Model | Accuracy | Avg latency | Cost for 75 |
|---|---|---|---|
| `gpt-6-luna` | 99% | 838 ms | $0.0013 |
| `gpt-4o` | 99% | 516 ms | $0.0116 |
| `gpt-6.1-terra` | 99% | 1140 ms | $0.0087 |
| `gpt-6.2-sol` | 97% | 1010 ms | $0.0130 |
| `gpt-4o-mini` (old default) | 93% | 671 ms | $0.0007 |
| Rules + classical ML (shipped first) | 100% | 0.15 ms | $0 |

With 75 rows, 1–2 errors is within noise, so the 97–99% group is effectively tied. The gap
to `gpt-4o-mini` is the real signal. The classical model's 100% is on synthetic data from the
same generator it trained on. On real merchant strings it does much worse (about half right on a small
hand-labelled set), which is why the LLM fallback still matters.

**Grounded tool-calling check**: three questions with known answers on the sample data,
asked through the real chat agent (total spend $339.97; Spotify +$2.00/mo; groceries $92.31).
Re-run on the Responses API in 0.3.0 (2026-12-11), cost fully measured including the
streamed answer:

| Model | Result | Avg time per answer | Measured cost per question |
|---|---|---|---|
| `gpt-6-luna` | 3/3 | ~4.6 s | $0.0003 |
| `gpt-6.1-terra` (default) | 3/3 | ~6.7 s | $0.0027 |
| `gpt-6.2-sol` | 3/3 (needs the Responses API; failed on Chat Completions) | ~5.5 s | $0.0052 |
| `gpt-4o` | 3/3 | ~4.6 s | $0.0060 |

On the Chat Completions path (local/gateway endpoints), terra also passes 3/3 at $0.0024.

Three questions is a smoke test, not a benchmark. Expanding it into a real tool-calling eval
is on the next-steps list.

**Incompatibilities found, and handled automatically by `aegis/llm.py`:**
1. GPT-6 models reject a custom `temperature` → resent without it.
2. GPT-6 models reject tool calls while reasoning is on (Chat Completions) → tool-calling
   turns are resent with `reasoning_effort="none"`. Turns without tools keep reasoning on.
   Models that refuse even that (`gpt-6.2-sol`) raise `ModelNeedsResponsesAPI` with a
   clear message instead of an opaque 400.

3. Some servers reject strict JSON-schema output → resent with plain JSON mode.

With the Responses API now the default for OpenAI, rules 1–2 matter only on the Chat
Completions path. All were caught by running against real models, not predicted by docs. The tests encode the
real error strings so a regression fails CI.

### Recommended model changes from here

Principle: **let the benchmark pick, not the brand.** This document was written with
Claude, and Claude models appear below as candidates; the comparison, not this document,
should decide.

1. **Fund the gateway (~$5 on OpenRouter) and run the cross-provider comparison**
   (`AEGIS_FRONTIER_MODELS` in `.env.example` lists the verified IDs). Then set a judge from
   a different provider than SMART.
2. ✅ **Tool calls on OpenAI's Responses API** (0.3.0): `gpt-6.2-sol` works and reasoning
   stays on. CrewAI stays on `gpt-4o-mini` until its LLM layer supports this.
3. **Local path:** benchmark `qwen4-35b-a3b` (open weights, Apache-2.0) through Ollama as
   the default `AEGIS_LLM_BASE_URL` model, and a local embedding model.
4. **Grow the 3-question check into a real tool-calling eval** in CI (budgeted key) before
   trusting any future smart-tier switch.
5. **Fine-tuning:** retire the OpenAI path; rerun QLoRA on a current small open model and
   keep it only if it beats the classical model per dollar.
6. **Process:** model names live only in config; pin dated snapshots where offered; rerun the
   comparison quarterly; update "models last reviewed" at the top of this section.

### What's next

1. ✅ **Shipped:** public repo, PyPI, website and demo video (0.3.x). Next: MCP and skills directories.
2. **Validate demand:** landing page ✅ built; 15–20 user conversations.
3. **Models:** ✅ OpenAI tier refreshed, ✅ Responses API. Next: the cross-provider comparison (needs OpenRouter credits).
4. **Code-executing analyst** (trimmed Phase 8): exact answers over the full transaction
   history in a sandbox, replacing semantic search over structured data.
5. **Approval-gated actions** (Phase 7, LangGraph): draft a cancellation or dispute and act
   only after the user approves.
6. **Weekly report** (trimmed Phase 5).
7. **Later:** Plaid adapter, encrypted local store, the stateless MCP 2026-07-28 spec when a
   remote endpoint is needed (stdio is unaffected).

---

## The single most important insight

**Phase 4 didn't replace Phase 1 — it wrapped it, and every interface since routes through
one shared service layer.** `aegis/analysis.py` is the seam: it exposes `get_transactions()`,
`spending_summary()`, and `scan_leaks()` over **live data (Sophtron) with a sample fallback**.
The CrewAI tools (`crew/tools.py`), the Phase-3 chat agent, and the Phase-6 MCP server **all
call the same `analysis.py` functions** — so the deterministic grounding logic is written once
and reused across every interface. Understand `monitor/leaks.py`, `rag/chroma_store.py`, and
`analysis.py` and you understand ~80% of what the agents can actually *do*.

```mermaid
flowchart TB
    subgraph L1["Layer 1: Foundations"]
        M[models.py] --- CFG[config.py]
    end
    subgraph L2["Layer 2: Phase 1 deterministic core"]
        SRC["sources/*"] --> C[ingestion/categorizer]
        P[ingestion/parser] --> C
        C --> R[rag/chroma_store]
        C --> LK[monitor/leaks] --> N[notify/notifier]
    end
    subgraph L25["Layer 2.5: shared service layer"]
        A["analysis.py<br/>get_transactions · spending_summary · scan_leaks"]
    end
    subgraph L3["Layer 3: interfaces (all ground via analysis.py)"]
        T[crew/tools.py + finance_crew.py]
        CH[chat/agent.py + app.py]
        MC[mcp/server.py + client.py]
    end
    subgraph L4["Layer 4: Trust layer (cross-cutting)"]
        TR[observability/tracing + cost]
        EV["eval/* + drift_monitor"]
        FB["feedback/* loop"]
    end
    L1 --> L2 --> L25 --> L3
    LK --> A
    R --> A
    A --> T
    A --> CH
    A --> MC
```

---

## Reading path (by layer)

### Layer 0 — Orientation (5 min)
Read the docs first to get the map:
1. `README.md` — folder layout + quickstart
2. `CHANGELOG.md` — what each release added

### Layer 1 — Foundations (shared vocabulary)
Everything depends on these:
1. `aegis/models.py` — the data shapes (`Transaction`, `Finding`) that flow through everything
2. `aegis/config.py` — env loading, cheap-vs-frontier model selection, `get_client()`,
   and the `CREWAI_STORAGE_DIR` setup (keeps CrewAI's SQLite inside `artifacts/`)

### Layer 2 — Phase 1: the deterministic core (understand fully first)
This is the engine; the crew later just calls into it.

**Ingestion pipeline** — start at `scripts/run_ingest.py`, then follow each call:
1. `aegis/ingestion/parser.py` — CSV → `Transaction[]` (simplest file; start here)
2. `aegis/ingestion/categorizer.py` — "rules first, classical-ML, then LLM fallback" pattern
3. `aegis/rag/store.py` — embed + cosine search (no heavy deps); `rag/chroma_store.py` is the
   Chroma-backed version used by the chat + MCP interfaces

**Monitor pipeline** — via `scripts/run_monitor.py`:
4. `aegis/monitor/leaks.py` — `_duplicate_charges`, `_subscription_hikes`, `summarize`
5. `aegis/notify/notifier.py` — console + Pushover

> Checkpoint: run both scripts, then open `artifacts/rag_store.json` to see the output.

### Layer 2.5 — the shared service layer (read before any interface)
`aegis/analysis.py` is the single source of truth every interface calls. It sits on top of the
Phase-1 core and adds **real-first data sourcing**: `get_transactions(days)` pulls live Sophtron
data when `SOPHTRON_*` creds exist, else falls back to the bundled sample; `spending_summary()`
and `scan_leaks()` build on it. `DEFAULT_DAYS` centralizes the analysis window. The crew tools,
the chat agent, and the MCP server are all thin adapters over these three functions — which is
why grounding logic never gets duplicated or drifts between interfaces.

### Layer 3 — Phase 4: the CrewAI team (the first agentic interface)
Read in this order — it mirrors how the crew is assembled:
1. `aegis/crew/tools.py` — **start here.** The bridge: exposes `analysis.scan_leaks()` and the
   Chroma search as CrewAI `@tool`s (so agents ground on the same live data as every other interface).
2. `aegis/crew/config/agents.yaml` — *who* the agents are (analyst, risk_critic, notifier).
3. `aegis/crew/config/tasks.yaml` — *what* they do + the `context:` chaining (analyze → review → notify).
4. `aegis/crew/guardrails.py` — the deterministic savings-total check (guards `notify_user`).
5. `aegis/crew/finance_crew.py` — **read last:** binds agents ↔ tools ↔ tasks, attaches the guardrail, defines the `Crew`.
6. `scripts/run_crew.py` — the entry point that calls `kickoff()`.

> Checkpoint: run `uv run --no-config --no-project --with-requirements crew-requirements.txt python scripts/run_crew.py` with verbose output — watch each
> agent pick a tool, the guardrail fire, and the $2.00 a month total (sample data).

### Layer 3.5 — more interfaces over the same service layer (Phases 3 & 6)
Once you've seen the crew, the other two interfaces are variations on the same idea: an LLM
that may **only** answer via tools that call `analysis.py`.

**Phase 3 — streaming chat** (`scripts/run_chat.py`):
1. `aegis/chat/agent.py` — a grounded tool-calling loop. Tools: semantic transaction search
   (`rag/chroma_store.py`), `spending_summary`, leak scan, account balances — all via `analysis.py`.
2. `aegis/chat/app.py` — the Gradio chat UI; shows which tools were called, then streams the answer.

**Phase 6 — MCP server + client** (`aegis/mcp/`):
3. `aegis/mcp/server.py` — an MCP SDK 2.x `MCPServer` (stdio) exposing `list_accounts`, `spending_summary`,
   `scan_for_leaks`, `get_transactions` as MCP tools. Its `main()` is the `aegis-finance-mcp`
   console script, so any MCP host (Cursor, Claude Desktop) can run it locally.
4. `aegis/mcp/client.py` — spawns the server, discovers tools, runs a grounded tool-loop.

> Checkpoint: `uv run python scripts/run_chat.py` and ask "how much did I spend on restaurants?";
> then wire `uvx aegis-finance-mcp` into an MCP host and ask "should I pay my statement now?".

### Layer 4 — The trust layer (cross-cutting)
Read last; these wrap everything:
1. `aegis/observability/tracing.py` — the `@trace` decorator seen on Phase-1 functions (also an OpenTelemetry span; `otel.py` adds GenAI spans for every LLM call)
2. `aegis/observability/cost.py` — per-call token + USD accounting → `artifacts/llm_calls.jsonl`
3. `aegis/eval/run_eval.py` + `aegis/eval/golden_dataset.jsonl` — the categorization eval gate
4. `aegis/eval/metrics.py` — groundedness (deterministic) + LLM-as-judge (faithfulness)
5. `aegis/eval/run_metrics.py` — full scorecard → `artifacts/eval_history.jsonl`
6. `aegis/dashboard/app.py` — Gradio dashboard that visualizes all of the above
7. `aegis/eval/drift_monitor.py` — baseline-vs-latest regression gate (D3); also watches the
   label-free `other_rate` (share of "Other") as an early data-drift signal for new merchants
8. `aegis/eval/frontier_bakeoff.py` — scores several models (accuracy/latency/tokens/~cost) to
   pick the cheapest that clears the bar; per-token prices pulled live from OpenRouter's public list

**Phase 4.5 / 4.6 data flow:**
```
run_metrics   -> accuracy + groundedness + judge + cost + latency -> eval_history.jsonl
LLM calls     -> cost.log_llm_call -> llm_calls.jsonl
dashboard     -> reads eval_history.jsonl + llm_calls.jsonl + traces.jsonl -> KPIs & trends
drift_monitor -> reads eval_history.jsonl -> baseline vs latest -> pass/warn/fail (exit code)
run_drift_check -> run_metrics -> drift_monitor -> notify on regression (scheduled job)
```

### Layer 5 — Fine-tuning & the model spectrum (Phase 9)
The categorizer is the testbed for **rules → classical ML → LLM → fine-tuned LLM**.
1. `aegis/finetune/dataset.py` — labeled train/val/test from synthetic-but-noisy merchants
2. `aegis/finetune/sklearn_model.py` — classical ML (TF-IDF + LogReg); trains in-sandbox
3. `aegis/finetune/openai_finetune.py` — managed OpenAI fine-tune (deprecated for many orgs)
4. `aegis/finetune/qlora_colab.py` — open-model QLoRA (run in Colab; needs GPU)
5. `aegis/finetune/bakeoff.py` — scores every path on the same held-out test set

```
dataset.build -> data/finetune_{train,val,test}.jsonl
sklearn_model.train -> artifacts/sklearn_categorizer.joblib
bakeoff.run -> {classical ML, base LLM, [fine-tuned LLM]} x {accuracy, latency, cost}
categorizer -> rules first; AEGIS_USE_SKLEARN=1 routes the rest through the retrained
               sklearn model, else the LLM (AEGIS_FT_MODEL when set, else CHEAP_MODEL)
```

### Layer 5.5 — the feedback loop (Phase 10)
Closes the "correct → learn → deploy" cycle so the model can be *fixed* by its user.
1. `aegis/feedback/review.py` — Gradio UI (`scripts/run_feedback.py`) listing recent
   transactions with the predicted category in an editable column.
2. `aegis/feedback/store.py` — records corrections to `private/feedback.jsonl` and promotes
   them into the human-verified golden set (`private/golden_real.jsonl`, deduped by description).
3. `aegis/feedback/retrain.py` — folds corrections into the classical-ML training data,
   retrains, scores on held-out merchants only, and discards a model that does worse.

```
review UI -> corrections -> private/feedback.jsonl
store.promote_to_golden -> private/golden_real.jsonl (grows the eval truth from real usage)
retrain.run -> synthetic base + corrections -> new sklearn model, kept only if held-out accuracy does not fall
AEGIS_USE_SKLEARN=1 -> categorizer uses the retrained model (correct -> retrain -> in production)
```

### Layer 6 — Real-data ingestion (`sources/`)
Turns the toy `sample_statement.csv` into *your actual card/bank statement* — **issuer-agnostic**,
with no card/bank names in the code. A tiny factory picks the right source by file type; every
source implements the same `.load()`, so everything downstream is format-agnostic.
1. `aegis/sources/__init__.py` — `load_source(path)` factory: `.csv` → CSV source, `.pdf` → PDF source
2. `aegis/sources/base.py` — the `TransactionSource` protocol (`.load() -> Transaction[]`)
3. `aegis/sources/redact.py` — strips card/account numbers **before** storage or any LLM call
4. `aegis/sources/normalize.py` — cleans noisy descriptors (`SQ *`, store #, city/state, phone)
5. `aegis/sources/csv_mapper.py` — maps arbitrary headers → schema: alias table first, LLM fallback
6. `aegis/sources/csv_source.py` — `CsvStatementSource` (auto-detects the sign convention)
7. `aegis/sources/pdf_source.py` — `PdfStatementSource` (text extract → redact → LLM-structure)
8. `aegis/sources/api_source.py` — `ApiStatementSource`: automated aggregator pull (no files)
9. `scripts/run_import.py` — import → redact → normalize → categorize → **real-data eval** → monitor

```
load_source(path) -> CSV source  | PDF source        (by extension)

CSV:  headers -> csv_mapper (aliases -> LLM fallback) -> mapping
      each row -> redact_text -> normalize_merchant -> Transaction(source_category=statement label)
      second pass -> auto-orient signs so spending is positive

PDF:  pdfplumber text per page -> redact_text -> LLM structures -> {date,desc,amount}[]
      each row -> normalize_merchant -> Transaction(source_category=None)   (regex fallback offline)

API:  provider fetch() -> dict[] -> field_map -> redact + normalize -> Transaction[]   (no files on disk)

run_import -> categorize -> (if statement labels present) compare vs source_category -> find_leaks -> notify
private/   -> git-ignored home for real statements
```

Why it matters: **PII redaction + local-first (or token-based API)** is the "ship
AI in a regulated environment" story; **statement labels as ground-truth** is a zero-cost eval set;
**alias-first / regex-fallback with LLM in the middle** is the "rules vs LLM — use the cheap
path when it works, LLM for the messy long tail" story (CSV headers *and* PDF structuring);
**the API pull source** is the "remove the manual step / no PII on disk" scaling story.

---

## Data flow at runtime

### Deterministic path (Phase 1)
```
CSV -> parse_csv -> categorize -> [Transaction...] -> find_leaks -> [Finding...] -> summarize -> notify
                                          \-> build_store -> artifacts/rag_store.json
```

### Real-data path (sources/)
```
statement (CSV or PDF) -> load_source() -> .load()
   CSV: map headers + redact + normalize
   PDF: pdfplumber text + redact + LLM-structure + normalize
-> categorize -> (accuracy vs bank labels if present) -> find_leaks -> summarize -> notify
```

### Agentic path (Phase 4)
```
run_crew -> FinanceCrew.kickoff
   financial_analyst  --uses--> scan_transactions / query_transactions   (analysis.py + Chroma)
        |  (task context)
        v
   risk_critic        --uses--> query_transactions                       (verifies grounding)
        |  (task context)
        v
   notifier           --uses--> send_notification
        |
        v
   savings_total_guardrail  (recomputes true total via analysis.scan_leaks; retries agent if wrong)
```

### Grounded chat / MCP path (Phases 3 & 6)
```
chat (run_chat) / MCP host (uvx aegis-finance-mcp)
   -> LLM tool-loop, tools call analysis.py: get_transactions | spending_summary | scan_leaks
      + rag/chroma_store semantic search
   -> model is instructed to answer only from tool output
```

---

## Key design decisions

- **Reuse over rewrite:** agent tools wrap Phase-1 functions, so grounding logic isn't duplicated.
- **Deterministic source of truth:** dollar amounts come from Python detectors, not the LLM.
  The guardrail enforces the LLM's stated total matches the detectors' computed total.
- **Cheap-vs-smart routing, chosen by measurement:** `gpt-6-luna` for categorization, `gpt-6.1-terra` for chat and summaries, a different model (`gpt-6.2-sol`) as judge.
- **Offline fallbacks:** no API key → rule-based categorization + hash embeddings, so the
  pipeline still runs.
- **Trust layer from day one:** eval gate + tracing exist before the system is "done".

---

## Suggested hands-on order (~45 min)
1. Layers 0–1 (10 min)
2. Layer 2 + run `run_ingest.py` and `run_monitor.py` (15 min)
3. Layer 3 + run `run_crew.py` with verbose output visible (15 min)
4. Layer 4 + run `run_eval.py` (5 min)

**Pro tip:** open `crew/tools.py` and `monitor/leaks.py` side-by-side — seeing the tool
wrapper next to the function it wraps is the fastest way to grasp how the agent layer
connects to the deterministic core.
