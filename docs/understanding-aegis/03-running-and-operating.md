# 3. Running and operating Aegis

Run everything from the project folder. If your global `uv` configuration points at a private package
mirror, add `--no-config` to every `uv` command (otherwise `uv.lock` gets rewritten with the
mirror's URLs, which must never be committed; CI blocks it).

## Setup

```bash
cp .env.example .env        # optional; every setting is documented inside
uv sync --group dev
uv run pytest               # all offline; 1 test is skipped because it needs CrewAI
```

## The Claude Desktop bundle (for non-coders)

```bash
uv run --no-config python scripts/build_mcpb.py    # -> dist/aegis-finance-<version>.mcpb (~100 KB)
```

The `.mcpb` file is a Desktop Extension (github.com/modelcontextprotocol/mcpb, server type `uv`).
Double-clicking it in Claude Desktop installs Aegis: Claude installs the bundle's lean
dependencies with uv (5 packages, ~37 with their own deps, ~80 MB; no Python needed) and shows a
settings screen (statements folder, optional OpenAI key, data folder). Source: `mcpb/`
(manifest, lean `pyproject.toml`, launcher, icon); the build adds the `aegis` package without
the CrewAI demo, stamps the version, and validates against the official v0.4 schema
(`mcpb/manifest.schema.json`). It is unsigned for now; `mcpb sign` can add a signature.

## Using it from an AI assistant (the product)

```bash
# Installed from PyPI:
uvx aegis-finance-mcp

# From this source tree, in Claude Code:
claude mcp add aegis -- uv --directory <path-to>/aegis-finance run --no-config aegis-finance-mcp
```

For Claude Desktop or Cursor, put the same command and arguments in the host's MCP config:

```json
{ "mcpServers": { "aegis": { "command": "uvx", "args": ["aegis-finance-mcp"],
  "env": { "AEGIS_IMPORT_DIRS": "~/Downloads" } } } }
```

## The web app

The chat needs an OpenAI key or a local model (`AEGIS_LLM_BASE_URL`); the other tabs do not.

```bash
uvx --from aegis-finance-mcp aegis-app            # installed package; settings in ~/.aegis/.env
uv run aegis-app                                  # same, from this source tree; settings in ./.env
uv run python scripts/run_app.py                  # http://127.0.0.1:7870
uv run python scripts/run_app.py --demo           # bundled sample only: safe to show or record
uv run python scripts/run_app.py --share --demo   # temporary public link; always with --demo
```

## Demo mode

`AEGIS_DEMO_SAMPLE=1` forces the bundled sample everywhere: live bank sync, statement files and
folder imports are ignored and their names never shown; chat search uses a sample-only index.
For demos inside Claude, register a second server with the switch on, and toggle between
**aegis** and **aegis-demo** in `/mcp`:

```bash
claude mcp add aegis-demo -e AEGIS_DEMO_SAMPLE=1 -- uv --directory <path-to>/aegis-finance run --no-config aegis-finance-mcp
```

Note: `claude mcp add` registers a server only for the folder it is run in (local scope).
Run it from the folder where you start `claude`, then restart Claude or use `/mcp` → Reconnect.

Tabs: Ask Aegis (chat), Observability, Review & correct, Add statements.

## Getting data in

| Way | How |
|---|---|
| Live bank sync | Set `SOPHTRON_USER_ID` and `SOPHTRON_ACCESS_KEY` (from Sophtron's developer page) in `.env` |
| Auto-import | `AEGIS_IMPORT_DIRS=~/Downloads`; new statements are picked up on the next question |
| Command | `uv run aegis-import ~/Downloads` to preview, `--yes` to import |
| Drag and drop | The "Add statements" tab |
| By hand | Copy CSV/PDF files into the statements folder |

Priority when several exist: aggregator → statement files → bundled sample. To use statement
files while Sophtron credentials are set, comment out the two `SOPHTRON_` lines.

## Live bank data (Sophtron)

```bash
uv run python scripts/run_sophtron.py --connections     # linked banks, accounts, freshness, refresh IDs
uv run python scripts/run_sophtron.py --refresh         # re-pull from the bank; answers MFA in the terminal
uv run python scripts/run_sophtron.py --refresh --all   # include checking and savings
uv run python scripts/sophtron_connect.py               # browser page: link new banks, refresh one
uv run python scripts/sophtron_daily_refresh.py         # one unattended refresh now
uv run python scripts/sophtron_daily_refresh.py --install --at 08:00   # daily launchd job
uv run python scripts/sophtron_daily_refresh.py --uninstall
```

Check freshness at any time:

```bash
uv run python -c "
from aegis import analysis; analysis.reset_cache(); s = analysis.spending_summary(90)
print('latest:', s['latest_transaction_date'], '| transactions:', s['transactions'], '| stale:', bool(s['data_warning']))"
```

Outputs of the daily job: `artifacts/sophtron_refresh_status.json` (last result) and
`artifacts/logs/sophtron_refresh.log` (one line per run; statuses only).

When a feed goes stale: the usual cause is the bank wanting a new login check. Run
`--refresh` in a terminal (or use the connect page) and complete the verification.

## Quality, cost and models

```bash
uv run python aegis/eval/run_eval.py                                     # accuracy gate
uv run python aegis/eval/run_metrics.py                                  # full run; feeds the dashboard
uv run python scripts/run_drift_check.py                                 # drift vs recent runs
uv run python -m aegis.eval.frontier_bakeoff data/finetune_test.jsonl    # model comparison
uv run python aegis/feedback/retrain.py                                  # retrain from corrections
```

## The CrewAI demo (its own environment)

```bash
uv run --no-project --with-requirements crew-requirements.txt python scripts/run_crew.py
```

## Tracing (optional)

```bash
pip install "aegis-finance-mcp[otel]"
export OTEL_EXPORTER_OTLP_ENDPOINT=https://<your collector, e.g. Langfuse's OTLP endpoint>
export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Basic%20<base64 of public:secret>"
```

Spans carry metadata only (models, tokens, cost, latency), never prompts or transactions.

## The demo video

One command per step in `marketing/video/pipeline/README.md`. The build also updates the copies the
landing page uses (`site/assets/demo*.mp4`). Sample data only.

## Releasing

1. Merge to `main` (CI must be green).
2. GitHub Actions → "Publish aegis-finance-mcp" → `testpypi`; install it in a clean environment
   and smoke-test over MCP.
3. Create the GitHub Release, attaching the `.mcpb` twice: with its version, and as `aegis-finance.mcpb`, which
   every download link uses. Publishing the release also publishes to PyPI. A version number can never be reused on PyPI.
