# Getting started with Aegis

Pick the setup that matches what you want. You can start with A and add the rest later.

| Setup | You get | You need |
|---|---|---|
| **A. Ask Claude** | Answers about your spending inside Claude Desktop | Claude Desktop. No coding |
| **B. Daily alerts** | A message for each new duplicate charge or price increase | A Mac, and comfort with Terminal |
| **C. Linked cards** | B without downloading statements | Your own Sophtron developer account |
| **D. Web app** | Aegis in your browser, without Claude: chat, dashboard, fixing categories | Terminal. An OpenAI key for the chat |

## A. Ask Claude

1. Install the [Claude Desktop app](https://claude.ai/download) and sign in. Claude in a browser is not enough.
2. [Download the Aegis extension](https://github.com/parul6695/aegis-finance/releases/latest/download/aegis-finance.mcpb) and double-click it.
3. In the settings screen, keep the statements folder on **Downloads**. The OpenAI key is optional.
4. Start a new chat and ask: *"Use Aegis: where does my money go?"* Allow Aegis if Claude asks. You'll see
   an answer from made-up sample data.
5. On your bank's website, download a statement as **CSV** (best) or PDF. Leave it in Downloads and ask
   again. There is nothing to upload to Claude.

Without an OpenAI key, PDFs are read with simpler rules and may miss rows, so prefer CSV.

**Claude Code:** install [uv](https://docs.astral.sh/uv/), then run
`claude mcp add aegis -e AEGIS_IMPORT_DIRS=~/Downloads -- uvx aegis-finance-mcp`.

**Cursor or another assistant:** install uv, then add this to your MCP settings:

```json
{ "mcpServers": { "aegis": { "command": "uvx", "args": ["aegis-finance-mcp"],
  "env": { "AEGIS_IMPORT_DIRS": "~/Downloads" } } } }
```

## B. Daily alerts (Mac)

To check once without any setup beyond uv, run `uvx --from aegis-finance-mcp aegis-alerts`. The steps below add
the daily schedule, which needs the source code.

1. Install [uv](https://docs.astral.sh/uv/), then get the code:

   ```bash
   git clone https://github.com/parul6695/aegis-finance.git
   cd aegis-finance
   uv sync
   cp .env.example .env
   ```

2. See it work on sample data. The first run shows an alert; the second says nothing is new:

   ```bash
   AEGIS_DEMO_SAMPLE=1 uv run aegis-alerts
   AEGIS_DEMO_SAMPLE=1 uv run aegis-alerts
   ```

3. In `.env`, set `AEGIS_IMPORT_DIRS=~/Downloads`. Download a statement, then check it:

   ```bash
   uv run aegis-alerts
   ```

4. **Alerts on your phone (optional).** Install [Pushover](https://pushover.net), create an
   application there, and put your user key and the application's token in `.env` as `PUSHOVER_USER`
   and `PUSHOVER_TOKEN`. The merchant and amounts in each alert pass through Pushover.

5. Turn on the daily check:

   ```bash
   uv run python scripts/sophtron_daily_refresh.py --install --at 08:00
   ```

   It runs while you are logged in, or on wake if the Mac was asleep. macOS may ask you to allow
   access to Downloads. Stop it with `--uninstall`. Keep the folder where it is: the job runs from it.

With statement files, Aegis knows only what is in the files you save. Add a new one each month, or
link your cards.

## C. Linked cards (optional)

1. Do steps 1–2 of B. Create a developer account at [Sophtron](https://sophtron.com), and put its keys
   in `.env` as `SOPHTRON_USER_ID` and `SOPHTRON_ACCESS_KEY`.
2. Link your bank. This opens a page on your computer; you sign in inside Sophtron's own window, so
   Aegis never sees your bank password:

   ```bash
   uv run python scripts/sophtron_connect.py
   ```

3. Check that it worked, then turn on the daily check (B, step 5):

   ```bash
   uv run python scripts/run_sophtron.py --connections
   ```

Your bank may ask you to verify again from time to time. Aegis alerts you, and
`uv run python scripts/run_sophtron.py --refresh` walks you through it. Linked cards take priority over
statement files.

## D. Web app (optional)

A page that runs on your own computer. It has a chat, an accuracy and cost dashboard, a place to fix wrong
categories, and drag-and-drop for statements. The Claude Desktop extension does not include it.

1. Install [uv](https://docs.astral.sh/uv/), then run this in Terminal. The first start takes a few minutes:

   ```bash
   uvx --from aegis-finance-mcp aegis-app
   ```

2. Your browser opens at http://127.0.0.1:7870. Keep Terminal open while you use it; press Ctrl+C to stop.
3. To use your own statements, drop them in the **Add statements** tab. Or have Aegis find them in Downloads:

   ```bash
   mkdir -p ~/.aegis && echo 'AEGIS_IMPORT_DIRS=~/Downloads' >> ~/.aegis/.env
   ```

4. **To use the chat**, add an [OpenAI API key](https://platform.openai.com/api-keys). OpenAI charges your
   account for each question. Run this with your own key, then start the app again:

   ```bash
   mkdir -p ~/.aegis && echo 'OPENAI_API_KEY=your-key' >> ~/.aegis/.env
   ```

## Do I need an OpenAI key?

No, not for Claude. Your Claude account writes the answers, and Aegis works out the numbers with regular
code. A key is yours alone, and only adds these:

| | Without a key | With a key |
|---|---|---|
| Questions in Claude, totals, alerts | Yes | Yes |
| Shops Aegis doesn't recognize | Filed under "Other" | AI picks a category |
| PDF statements | Simple reading; may miss rows | Read by AI |
| CSV files with unusual column names | May not be read | Matched by AI |
| Chat in the web app | No | Yes |

With a key, some statement text goes to OpenAI, with card numbers masked. See the
[privacy policy](https://parul6695.github.io/aegis-finance/privacy.html).

## What happens each day

```
refresh linked cards → look for duplicates and price increases → alert once per new finding
                     → re-check the categories you corrected → alert once if accuracy slips
```

## What to expect

- **How fast is an alert?** Days, not minutes. The bank posts the charge, the feed picks it up, then the
  next daily check sees it.
- **What does it catch?** The same charge twice on one day, and a subscription costing more than before.
- **What doesn't it catch?** Fraud, unknown merchants, unusual amounts, or bank account (non-card) activity.
  Keep your bank's own fraud alerts on.
- **What leaves my computer?** Your assistant sees the results it asks for. OpenAI, Sophtron and Pushover
  receive data only if you set them up. See the [privacy policy](https://parul6695.github.io/aegis-finance/privacy.html).

## If something looks wrong

| Problem | Try |
|---|---|
| "No application" opens the `.mcpb` file | Install and open the Claude Desktop app first. Then right-click the file → **Open With** → **Claude**, or in Claude go to **Settings → Extensions → Advanced settings → Install Extension** |
| Claude doesn't use Aegis | Check it is turned on in **Settings → Extensions**, start a new chat, and begin with "Use Aegis:" |
| Answers say "sample data" | No statement was found. Run `uv run aegis-import ~/Downloads` to see what is recognized |
| "Data may be out of date" | Download a newer statement, or run `run_sophtron.py --refresh` |
| No phone alert | Run `uv run aegis-alerts --all` to send current findings again, and look for "Pushover failed" |
| A category is wrong | Start the web app (D), open **Review & correct**, fix it and retrain. Set `AEGIS_USE_SKLEARN=1` to use the retrained model |
