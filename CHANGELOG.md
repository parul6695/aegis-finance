# Changelog

## 0.3.4 — a daily check you can rely on

- **New on/off switch:** `aegis-daily on`, `aegis-daily off`, and `aegis-daily` to see if it's on and when it last
  worked. No source code needed any more: `uv tool install aegis-finance-mcp`.
- **Fixed: the daily check could fail without telling you.** It ran once, often before Wi-Fi was back after sleep, and
  then gave up until the next day. It now waits for a connection, tries again every hour, catches up if the laptop
  was off, and tells you if it keeps failing.
- **Fixed: a new user could get a daily alert about a made-up charge.** With no statements or linked cards, the check
  used the sample data. It now says there is nothing to check yet.
- An alert that doesn't reach your phone is sent again within an hour, not the next day.
- Fixed: new statements were ignored for up to 30 seconds after a computer started.
- Tested with the newest packages, including `openai` 3.x. GitHub build tools updated.

If you turned on the daily check before, run `aegis-daily on` once to get the new behavior.

## 0.3.3 — an honest feedback test

- **Fixed: retraining accuracy was inflated.** The new model was scored on a set that included the corrected
  items it had just trained on. It is now scored only on merchants that appear in no correction, and says
  "not measured yet" when there are too few. The old before/after figure is removed from the docs.
- A retrained model that does worse on unseen transactions is discarded. It used to be saved regardless.
- The daily job re-checks all your corrections as test cases and alerts once if accuracy slips by more than
  5 points. Free, and nothing leaves your computer.

## 0.3.2 — the web app, explained

- New `aegis-app` command opens the web app: `uvx --from aegis-finance-mcp aegis-app`.
- Without an OpenAI key, the app's chat says what to do (ask in Claude for free, or where to add a key).
  A wrong key, no credit or no connection is explained in plain words too.
- The app's header showed "Sample data" even when it was using your statements. Fixed.
- One "Choose how to use it" section on the PyPI page, README and website: every way to run Aegis, with or
  without code, and with or without a key.
- The setup guide covers the web app, and what works with and without a key.

## 0.3.1 — clearer first run

- Before a statement is added, assistants now show the sample answer first, then name the exact folder to
  save a statement in. They used to open with "I can't tell you" and "the folder Aegis reads".
- Tools no longer fail when the OpenAI key is empty, wrong or out of credit: Aegis uses its own rules.
- If macOS blocks the Downloads folder, answers still work and say how to allow it.
- Fixed: tools called at the same time right after adding a statement could mix sample and real numbers.
- One unreadable statement no longer breaks every answer, and Windows-encoded CSV files are read.
- One download link that always points to the latest Claude Desktop extension, on the website, PyPI page,
  README and setup guide.
- The setup steps say to install the Claude Desktop app first, and what to do if the file won't open.

## 0.3.0 — current MCP, Responses API, tracing

**MCP (the product surface)**
- MCP Python SDK **1.26 → 2.3**: the server now speaks the **2026-07-28** protocol and still
  serves hosts on the older 2025-11-25 handshake (both verified over real stdio).
- Every tool is annotated **read-only** and returns **typed structured output** (an
  advertised output schema plus `structured_content`; the JSON text content is unchanged).
- New **resources**: `aegis://data-source` (where data comes from, which files, privacy
  mode) and `aegis://categories`.
- Server reports its name, title and version.

**LLM calls**
- Tool-calling agents (chat, MCP demo client) use OpenAI's **Responses API** when talking to
  OpenAI directly, so reasoning stays on during tool calls and `gpt-6.2-sol` works. Local and
  gateway endpoints keep Chat Completions. Override with `AEGIS_API_STYLE`.
- **Strict JSON-schema output** for categorization (enum of the categories), PDF
  structuring and CSV header mapping, with automatic fallback to JSON mode for servers that
  don't support it.

**Observability**
- **OpenTelemetry GenAI spans** for every LLM call (model, tokens, cost, latency; retries
  visible as error spans), nested under pipeline steps. Opt-in OTLP export
  (`pip install "aegis-finance-mcp[otel]"` + `OTEL_EXPORTER_OTLP_ENDPOINT`, e.g. Langfuse).
  **Metadata only**: prompts and transaction text are never recorded (tested).
- The chat agent now logs the **streamed final answer's** cost; chat cost was previously
  under-reported by about a third. Measured: $0.0027 per question on `gpt-6.1-terra`.

**Getting data in without the chore (all local)**
- **Auto-import** (opt-in): `AEGIS_IMPORT_DIRS=~/Downloads` and new bank statements are picked
  up on the next question, with no restart. Recognized by structure (CSV columns that parse as
  dates and amounts; PDFs that read as statements), never by file name; copied, never moved;
  imported once by content hash; scanned at most every 30 s.
- **`aegis-import`** command: previews by default, imports with `--yes`.
- **"Add statements" tab** in the app for drag-and-drop. Hidden, and imports disabled, on the
  public demo (`AEGIS_PUBLIC_DEMO`), where one visitor's upload would reach the next.
- A running server now notices files added to the statements folder (the cache tracks them).
- The `aegis://data-source` resource reports the import folders.

**From the first live test inside Claude (real data)**
- Three new categories, **Health**, **Fees**, **Personal Services**: medical bills, bank fees and
  paid services had made "Other" 49% of 90-day spending. Now 0% on the same data.
- Categorization uses the bank's own label (e.g. "Health & Wellness") before any model, runs
  the remaining LLM calls in parallel (one per distinct merchant), and remembers answers in
  `artifacts/category_cache.json`. First call on ~100 real transactions: 111 s → 3.6 s
  (1.2 s on later starts); the host had moved the 111 s call to the background.
- `list_accounts`: checking/savings no longer report their balance as `amount_owed`; generic
  account names get the bank's name; a paid card shows no due-date countdown; every account
  carries `last_updated` and a `data_warning` when stale.
- Warehouse clubs and supermarket chains count as Groceries even when the bank labels them
  "Shopping" (one mislabelled charge could hide most of a month's groceries).

**One-click install for Claude Desktop**
- New MCPB bundle (`scripts/build_mcpb.py` → `dist/aegis-finance-<version>.mcpb`, ~100 KB): double-
  click to install, no Python needed. A settings screen picks the statements folder (default
  Downloads), an optional masked OpenAI key, and the data folder. Lean dependencies: the MCP
  server runs on 5 packages (~80 MB installed) instead of the full package's ~650 MB. Validated
  against the official v0.4 schema and the `mcpb` CLI; built in CI.
- `AEGIS_INSTALLED=1` forces installed-mode paths even when a pyproject.toml sits alongside.

**CrewAI demo**
- The crew's memory is off: with it on, agents recalled findings and totals from earlier runs
  (including runs on live data) into later ones, so a sample-data demo could quote
  real charges and out-of-date totals.
- The savings guardrail now also requires every dollar figure in the message to trace to a
  finding, its evidence or the true total (deterministic groundedness). Before, any message that
  merely contained the right number passed, even next to an invented total.

**Demo mode**
- `AEGIS_DEMO_SAMPLE=1` (or `scripts/run_app.py --demo`) forces the bundled sample everywhere:
  live sync, statement files and imports are ignored and file names hidden. An `aegis-demo`
  MCP registration with the switch on lets you toggle demos inside Claude.
- Demo mode keeps the feedback loop separate: corrections, the golden set and the retrained
  model go to `private/demo/` and `artifacts/demo/`, so a demo never mixes sample merchants into
  real labelled data. Metrics records carry `data_source`; the drift monitor compares like with like.
- Fixed a privacy leak: the chat's search index was one shared index reused across data
  sources (a sample demo could search live transactions) and never refreshed. Now one index
  per data source, rebuilt when its data changes; the legacy index is deleted.

**Live bank data (Sophtron)**
- Results carry `latest_transaction_date` and a plain `data_warning` when data is over 14 days
  old, so a stalled bank feed no longer reads as "you spent nothing".
- `scripts/run_sophtron.py --refresh`: ask Sophtron to re-pull each account from the bank,
  answering any bank verification in the terminal (input hidden, never logged).
- `scripts/run_sophtron.py --connections`: list linked bank logins with their refresh IDs.
- `scripts/sophtron_connect.py`: a local page (127.0.0.1, one-time token) listing every
  connection, with Sophtron's own widget to link new accounts or refresh one.
- `scripts/sophtron_daily_refresh.py`: unattended daily refresh (`--install` adds a launchd job);
  notifies only when a bank needs verification, a refresh fails, or data is still stale.
- Fixed: the chat failed from the second message on with Gradio 6 history (structured parts
  rejected by the Responses API).

**Positioning**
- Tagline: "Aegis: a private finance guardian for the AI assistant you already use."
- **Landing page** (`site/`): static, self-hosted fonts, no third-party requests, cookies or
  analytics; privacy ledger, feature list, privacy policy. Deployed to GitHub
  Pages by `.github/workflows/site.yml`.
- **Feature video** (86 s, sample data, AI voice): on the landing page, and rebuilt from scratch by
  `marketing/video/pipeline/`.

**Packaging**
- **CrewAI is no longer a dependency** (every CrewAI release requires `mcp<2`). The crew demo
  runs from its own environment (`crew-requirements.txt`; command in README). Install
  shrinks from 157 to 121 packages (935 MB → 648 MB).
- CrewAI telemetry is turned off by default (local-first).
- The CrewAI demo code is no longer shipped in the wheel (it stays in the repo for demos).

**Alerts**
- New setup guide, `docs/GETTING_STARTED.md`: ask Claude, daily alerts, linked cards.
- New `aegis-alerts` command, and the daily job now runs it: each new duplicate charge or price
  increase is sent once (console, macOS notification, optional Pushover). A failed delivery is
  retried. Before, the daily job only reported bank-connection problems. Works without linked
  accounts too, on statement files.

**Fixed**
- `mcp/client.py` passed a `timedelta` timeout, which SDK 2.x rejects (found by a live run).
- **Privacy:** when a CSV's headers weren't recognized, up to three raw rows were sent to the
  LLM for column mapping before redaction. They are now redacted first (regression test added).
- "Run metrics now" crashed (division by zero) when the demo's private golden set existed
  but was empty, as left behind by a promote with no corrections. An empty set now falls back
  to the committed one, and promote no longer writes an empty file (tests added).
- Calls logged before their model had a price stayed "unpriced" forever, and the dashboard's
  advice could not clear them. They are now costed from their stored tokens once a price is known.
- On sample data, assistants advised new users to connect their bank, because `list_accounts`
  said an aggregator was missing. It and the server instructions now point to statement files.
- Privacy and accuracy wording: statement files stay on your computer, but your assistant's
  model does see the results it requests. The site, extension and READMEs now say so.
- Sample statement: both Spotify charges are on the same card, and Netflix bills monthly
  (Jul 3 and Aug 3) instead of twice in 15 days, so the demo shows one clear price increase
  instead of charges that look ambiguous.

**Breaking**
- MCP tool results are structured objects; hosts reading the JSON text are unaffected.
- `scripts/run_crew.py` must be run with the crew environment command.
- `pip install aegis-finance-mcp` no longer installs CrewAI.

**Not in this release**
- Cross-provider model comparison (the OpenRouter account has no credits).


## 0.2.1 — model refresh (merged; shipped as part of 0.3.0, never published separately)

**Changed (defaults, chosen by measurement; see ARCHITECTURE.md "How the defaults were chosen")**
- `AEGIS_CHEAP_MODEL`: `gpt-4o-mini` → **`gpt-6-luna`** (99% vs 93% on the categorization
  bake-off, all JSON paths verified).
- `AEGIS_SMART_MODEL`: `gpt-4o` → **`gpt-6.1-terra`** (passes the grounded tool-calling
  check; cheaper than `gpt-4o`).
- `AEGIS_JUDGE_MODEL`: now **`gpt-6.2-sol`** by default, a different model from SMART, so evals no
  longer grade their own model.
- `AEGIS_CREW_MODEL`: pinned to `openai/gpt-4o-mini` (CrewAI can't disable reasoning, which
  GPT-6 tool calls require).
- Prices added for the GPT-6 tiers.

**New**
- `aegis/llm.py` handles a second incompatibility: models that reject tool calls while
  reasoning is on get `reasoning_effort="none"` for tool turns only. Models that need the
  Responses API raise `ModelNeedsResponsesAPI` with a clear message.
- Bake-off: routes through the gateway when `AEGIS_GATEWAY_API_KEY` is set (one key, any
  provider), accepts either golden-set format, runs in parallel, saves
  `artifacts/frontier_bakeoff.json`.

**Fixed**
- A blank `AEGIS_*_MODEL=` in `.env` produced an empty model name; blank now means "default".

## 0.2.0 — local-first release

**New**
- **Your own statements, locally:** drop exported CSV/PDF statements into
  `~/.aegis/statements/` (or `AEGIS_STATEMENTS_DIR`). Overlapping exports are de-duplicated;
  real double charges inside one statement are kept for the leak detector.
- **Privacy modes:** `AEGIS_OFFLINE=1` (never call an LLM) and `AEGIS_LLM_BASE_URL` (any
  OpenAI-compatible endpoint, e.g. a local Ollama model).
- **Prompt-injection hardening** (`aegis.safety`): merchant text in every tool result
  (MCP, chat, CrewAI) has invisible/bidi characters stripped, is length-capped, and has
  instruction-like text replaced with a visible flag. The MCP server's instructions mark tool
  data as untrusted.
- Every result reports **`data_source`** (`aggregator` / `statements` / `sample`) so an
  assistant never presents demo data as yours.
- **Agent Skill** at `skills/aegis-finance/SKILL.md`.
- **Config-only model swaps:** every chat call goes through `aegis/llm.py`, which retries
  without `temperature` for models that reject it. New settings: `AEGIS_CREW_MODEL` (CrewAI
  no longer hardcodes a model in YAML), `AEGIS_JUDGE_MODEL` (eval records `self_judged`),
  `AEGIS_MODEL_PRICES` (unknown models are logged `priced: false` instead of a silent $0),
  `AEGIS_NO_TEMPERATURE_MODELS`.
- **Test suite + CI:** 59 offline tests (categorizer, leak detectors, analysis layer, MCP
  tools end-to-end, injection defenses, model plumbing) and an offline accuracy gate.

**Fixed**
- `uvx aegis-finance-mcp` crashed without aggregator credentials: the 0.1.x wheel did not
  include the sample statement. It now ships inside the package (`aegis/sample_data/`).
- An installed package tried to write logs into `site-packages`. All writes now go to
  `AEGIS_HOME` (default `~/.aegis`; the project folder in a source checkout).
- Short categorizer rules matched inside other words ("WINN-DIXIE" and "DINNER" became
  Travel, "SHELLFISH" became Transport). Short keys now match whole words only.

**Changed**
- `get_transactions` now returns `{"data_source", "transactions"}` instead of a bare list.

## 0.1.1
- Unified demo UI, Hugging Face Space, docs diagrams.

## 0.1.0
- First release of the MCP server (`list_accounts`, `spending_summary`, `scan_for_leaks`,
  `get_transactions`).
