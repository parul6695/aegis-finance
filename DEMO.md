# Aegis — live demo runbook

A tight, "show don't tell" script for presenting Aegis to a technical audience.
Target length: **8–12 minutes**. Everything below is copy-paste runnable.
For a hands-off version, use the 86-second video: `site/assets/demo.mp4`.

---

## 0. The 30-second framing (say this first)

- **What it is:** "Aegis is a private money assistant for Claude and other AI assistants. It is local-first: it reads my statements on my machine, categorizes every transaction, hunts for
  money leaks (duplicate charges, subscription hikes), and answers only through tools, with
  evaluation, observability and a feedback loop built in."
- **How it's built:** "An MCP server (SDK 2.x, 2026-07-28 protocol) over one shared
  `analysis.py` service layer. Rules plus a scikit-learn classifier do the categorizing, with
  `gpt-6-luna` only as a fallback; `gpt-6.1-terra` on the Responses API drives the built-in
  chat; a different model, `gpt-6.2-sol`, judges quality. CrewAI runs a multi-agent crew,
  Chroma powers chat search, Gradio the UI, and OpenTelemetry the tracing."
- **Builder takeaway:** "For a narrow, high-volume task, don't reach for an LLM by default
  — a TF-IDF classifier was more accurate, ~40× faster, and free. And wrap the LLM in a
  deterministic guardrail so it can't invent numbers. Those two calls are the whole
  trust story."

---

## Demo data: sample by default

**Demos use the bundled sample data** (decided 2026-12-16). Real cards are only for private
1:1 sessions with people you trust. The demo switch, `AEGIS_DEMO_SAMPLE=1`, forces the sample
everywhere: live bank sync, your statement files and folder imports are ignored, their names
are never shown, and chat search uses a separate sample-only index.

| Where you demo | Use |
|---|---|
| Web app | `uv run --no-config python scripts/run_app.py --demo` (header badge: "Sample data (demo mode)") |
| Inside Claude | The **aegis-demo** MCP server (registered with `AEGIS_DEMO_SAMPLE=1`). In `/mcp`, disable **aegis** and enable **aegis-demo** while presenting; switch back after |
| Public link | Always `--share --demo` |

To register aegis-demo on another machine (from the folder you start Claude in):

```bash
claude mcp add aegis-demo -e AEGIS_DEMO_SAMPLE=1 -- uv --directory <path-to>/aegis-finance run --no-config aegis-finance-mcp
```

## Live-data check (only for a private demo on real cards)
```bash
uv run --no-config python scripts/run_sophtron.py --connections   # every bank: data updated recently?
uv run --no-config python scripts/run_sophtron.py --refresh       # if not: re-pull (answer bank MFA)
```
If a feed is stale, Aegis says so up front ("Data may be out of date…"). That is a good beat to
show on purpose: silence would read as "you spent nothing".

## Pre-flight (do this BEFORE you're on stage)

```bash

# 1. .env needs OPENAI_API_KEY (the chat and LLM fallback use it). Demo mode ignores the
#    Sophtron credentials, so nothing else is needed.

# 2. Pre-warm metrics + traces so the dashboard isn't empty on stage (sample data).
AEGIS_DEMO_SAMPLE=1 uv run --no-config python aegis/eval/run_metrics.py

# 3. Launch the unified app in demo mode (pre-warms the sample search index).
uv run --no-config python scripts/run_app.py --demo     # → http://127.0.0.1:7870

# 4. In Claude: /mcp → disable aegis, enable aegis-demo.
```

Open `http://127.0.0.1:7870` and leave it on the **💸 Ask Aegis** tab. The blue header
shows badges (`Data: 🟡 Sample data (demo mode)`, `LLM: 🟢 OpenAI · gpt-6.1-terra`). Say up
front that it's a realistic synthetic statement, and that the same code runs on live bank data.

> **Fallback:** if stage wifi is flaky, add `AEGIS_OFFLINE=1` (rules and classical ML only; the
> chat tab needs an LLM, the MCP tools don't). Keep a screen recording of the beats as a last resort.

---

## A live URL to share with the audience

**Primary (works anywhere, no hosting): a temporary public link from your machine.**
Gradio can expose the running app on a `*.gradio.live` URL (~72h) — zero cost, no PRO,
no deploy:

```bash
uv run python scripts/run_app.py --share --demo   # prints https://xxxx.gradio.live
```

- **Always add `--demo`:** without it, the link would expose your real data to anyone who has it.
- Stop the process to take the link down. Only use `--share` while you want it public.

**Installable server (for the MCP beat): live on PyPI.**

```bash
uvx aegis-finance-mcp        # any machine, pulls from https://pypi.org/project/aegis-finance-mcp/
```

---

## The 5-beat demo (show, don't tell)

### Beat 1 — Grounded chat (the wow) · ~2 min · tab "💸 Ask Aegis"
Type, one at a time:
1. `Where is most of my money going?`
2. `How much did I spend on restaurants?`
3. `Any duplicate charges or price hikes I should worry about?`

**Point out:** the UI shows *which tools were called* before the answer streams. Say:
"The numbers come from tools that read the transactions, and you can see which ones ran.
The model is told never to invent a figure."

### Beat 2 — Multi-agent orchestration + guardrail · ~2 min · terminal

> **Audience:** technical deep-dives (shows a second agent framework). Skip it
> for a general audience.
```bash
AEGIS_DEMO_SAMPLE=1 uv run --no-config --no-project --with-requirements crew-requirements.txt python scripts/run_crew.py
```
Narrate the crew: **analyst → risk-critic → notifier**. Say: "This is the deterministic
seatbelt — the guardrail recomputes the true total in Python and rejects the agent's message if
the total is wrong or any dollar figure doesn't trace to a finding." It only fires when the
model gets a number wrong, so don't promise it will; if it does, point at the retry.

### Beat 3 — MCP: Aegis as a reusable product · ~2 min · Claude (aegis-demo enabled)
In Claude, with **aegis-demo** enabled and **aegis** disabled in `/mcp`, ask:
`Where does my money go, and is anything costing me more than it should?`

(The sample has no linked bank accounts, so skip balance / "should I pay" questions in demos;
on live data those use `list_accounts`.)

**Point out:** the host is calling *your* MCP tools (`spending_summary`, `scan_for_leaks`),
marked read-only, with typed results. Say: "It's not a script — it's an installable server any agent can consume:
`uvx aegis-finance-mcp`."

### Beat 4 — The trust layer · ~2 min · tab "📊 Observability"
Click **Run metrics now**, then walk the KPIs: categorization accuracy, groundedness,
LLM-judge, **cost per run and ROI (savings ÷ cost)**, latency, and the quality-over-time
trend. Say: "This is what separates a product from a prompt — I can prove quality, cost,
and catch drift before users do."

### Beat 5 — The feedback loop (closer) · ~2 min · tab "✍️ Review & correct"
1. Edit one wrong category in the **corrected** column → **Save corrections**.
2. Click **Promote to golden + retrain**.
3. Show the result: corrections learned, and accuracy on transactions it never saw.

In demo mode, corrections, the golden set and the retrained model live in separate `demo`
folders, so this never touches your real labelled data or model.

Say: "The user can *fix* the model. Corrections become golden-set truth, the classical
model retrains, and the new model goes live — correct → learn → deploy, closed."

---

## Show the internals (if asked / for the deep-dive slot)

Open these side-by-side — this is the "expose the guts" moment:

| File | Why it's the interesting part |
|---|---|
| `aegis/analysis.py` | The seam — one service layer every interface (chat, crew, MCP) grounds on |
| `aegis/crew/guardrails.py` | The deterministic check that stops the LLM inventing totals |
| `aegis/sources/sophtron_source.py` | Real-world mess: HMAC auth + de-duping mirror DEBIT/CREDIT postings |
| `aegis/ingestion/categorizer.py` | The "rules → classical ML → LLM" cascade (cheap path first) |
| `aegis/mcp/server.py` | ~40 lines turning the whole thing into an installable MCP server |

Architecture + reading path: see [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## Tool comparisons (a high-signal slide)

| Decision | What I tried | Winner & why |
|---|---|---|
| Categorizer | rules → classical ML → LLM → fine-tuned | **Classical ML** for known merchants (accurate, ~ms, $0); LLM for the long tail |
| Model tier | `gpt-4o-mini`, `gpt-4o`, `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.2-sol` | **luna** for categorization (99% vs 93% for mini, a tenth of `gpt-4o`'s cost); **terra** for chat (3/3 grounded checks, cheaper than `gpt-4o`) |
| Fine-tuning | OpenAI FT vs QLoRA | OpenAI self-serve **deprecated** → QLoRA (you own the weights) |
| Grounding | trust LLM math vs deterministic guardrail | **Guardrail** — LLMs are unreliable at arithmetic |
| Ingestion | manual CSV/PDF vs aggregator API | **Statement files** by default: no bank login, no third party. API sync stays optional |
| RAG store | numpy cosine vs Chroma | **Chroma** for chat; numpy fallback keeps it dependency-free offline |

---

## Reset between runs

```bash
# The feedback loop writes to private/ ; reset if you want a clean "before" for beat 5.
# (Only touch these if you deliberately want to repeat the retraining demo.)
#   private/feedback.jsonl        <- corrections captured in the UI
#   private/golden_real.jsonl     <- promoted golden set
```

---

## One-command cheat sheet

```bash
AEGIS_DEMO_SAMPLE=1 uv run --no-config python aegis/eval/run_metrics.py   # populate the dashboard
uv run --no-config python scripts/run_app.py --demo   # unified UI → :7870 (always --demo in public)
AEGIS_DEMO_SAMPLE=1 uv run --no-config --no-project --with-requirements crew-requirements.txt python scripts/run_crew.py  # beat 2
uvx aegis-finance-mcp                        # beat 3: MCP server for a host
```
