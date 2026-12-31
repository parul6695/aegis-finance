# 4. Questions and answers

The reasoning behind decisions that look odd at first sight. Grouped by topic.

## Models and LLM APIs

**Which models does Aegis use, and why those?**
Chosen by measurement in December 2026, not by name. Cheap tier `gpt-6-luna` (99% vs 93% for
the old `gpt-4o-mini` on 75 synthetic transactions, about $0.00002 per transaction). Smart
tier `gpt-6.1-terra` (answered every grounded-chat check; cheaper than `gpt-4o`). Judge
`gpt-6.2-sol` (a different model, so evals don't grade their own model). CrewAI stays on
`gpt-4o-mini` (see below). Full results: `ARCHITECTURE.md`, "How the defaults were chosen".
Only OpenAI models have been compared so far; the cross-provider run needs gateway credits.

**Why are there two OpenAI APIs in the code (Responses and Chat Completions)?**
The Responses API is OpenAI's current API: tool calls keep reasoning on, and some models
(`gpt-6.2-sol`) can only call tools there. Local servers (Ollama, LM Studio, vLLM) and most
gateways implement Chat Completions. `uses_responses_api()` picks per endpoint.

**Why is `temperature=0.2` still set in `chat/agent.py` and `mcp/client.py`?**
That line is on the Chat Completions path only, which runs for local or gateway endpoints
(or `AEGIS_API_STYLE=chat`). Those models accept `temperature`, and a low value keeps finance
answers consistent. Reasoning models reject it; `llm.chat_completion()` then resends without
it and remembers the model. The Responses API path never sends `temperature`.

**Why match provider error messages instead of keeping a list of model names?**
A list of names goes stale with every model release. The error tells us exactly what the
model refused. The cost: if a provider rewords its error, the rule needs updating; the tests
replay the real error strings so a change shows up in CI.

**Why strict JSON schemas?**
"JSON mode" guarantees valid JSON, not the right shape. A strict schema guarantees the shape,
and an enum makes an invalid category or column name impossible. Servers that don't support
it fall back to JSON mode automatically.

**What is the CrewAI crew for, and why does it matter?**
A demo of multi-agent orchestration with a deterministic safety check: an analyst finds leaks,
a critic removes anything unsupported, a notifier writes the message, and a Python guardrail
rejects the message unless it states the true total and every dollar figure traces to the
data. It is portfolio and teaching material, kept to show a second agent framework;
the product (Aegis inside an assistant through MCP) and the web app do not use it, and it is
not shipped in the published package (`exclude = ["aegis/crew"]`, enforced in CI). Run it from
the repo. Its memory is off, because recalled findings from earlier runs once leaked into
later ones.

## MCP and packaging

**Why did the MCP server move to SDK 2.x?**
SDK 2.x speaks the 2026-07-28 protocol; the newest 1.x (1.30) only speaks 2025-11-25. The
2.x server still serves older hosts that use the `initialize` handshake.

**Why is CrewAI in its own environment?**
Every CrewAI release requires `mcp<2`, which cannot coexist with the 2.x server in one
install. The crew never imports the server, so it runs from the source tree with
`crew-requirements.txt`. Side effect: the published install shrank from 157 to 121 packages
(935 MB to 648 MB).

**Why is CrewAI pinned to `gpt-4o-mini`?**
GPT-6 models refuse tool calls on Chat Completions while reasoning is on, and CrewAI's LLM
layer cannot turn reasoning off.

**What is the difference between `chat/agent.py` and `mcp/client.py`?**
See the comparison in the [module guide](02-module-guide.md#chatagentpy-vs-mcpclientpy): the
first is the built-in web chat calling Python directly; the second is a demo agent that talks
to the MCP server over the protocol, like Claude Desktop does.

## Data and live bank sync

**Is the web app using real card data?**
Yes, whenever Sophtron credentials are set; the aggregator has priority over statement files
and the sample. Every answer carries `data_source`.

**Where do the Sophtron credentials live?**
In a `.env` file as `SOPHTRON_USER_ID` and `SOPHTRON_ACCESS_KEY`, taken from Sophtron's
developer page. In a checkout, Aegis reads the `.env` in the project folder.
`.env` files are git-ignored. Aegis never sees bank passwords; Sophtron holds those.

**Why did answers say "no spending" when there clearly was spending?**
The aggregator only returns what it last fetched. A bank login that needs a new verification
stops syncing silently. Aegis now adds `data_warning` when the newest transaction is more than
14 days old, and the assistant is told to say it first.

**Do I have to refresh manually to get live data?**
Mostly no: the aggregator re-syncs on its own. A manual refresh is needed when a bank asks
for verification again. The daily check (`aegis-daily on`) refreshes
automatically and notifies you only when a bank needs verification, a refresh fails, or data
is still stale.

**What if the laptop is asleep or offline when the daily check is due?**
The job wakes every hour and at login, and runs only if today's check hasn't worked yet. With no
connection it waits up to three minutes, then tries again an hour later. It tells you after three failed tries in a
day, or after two days without a good check. Before 0.3.4 it tried once and failed silently.

**How do money alerts work, and how fast are they?**
The daily job refreshes linked cards, runs the two detectors, and sends each new finding once. A charge
is seen only after the bank posts it and the feed picks it up, so expect a delay of days, not minutes.
It flags same-day duplicates and subscription price increases. It does not detect fraud, unknown
merchants or unusual amounts. The Mac must be on (a missed run happens on wake).

**How do I see which banks are linked, and link more?**
`scripts/run_sophtron.py --connections` lists them by bank name. To link more, run
`scripts/sophtron_connect.py` and use "Link a new account", which opens Sophtron's own widget.
Sophtron does not appear to provide a hosted page listing your connections; its documented UI
is the embeddable widget.

**Why does the same bank sometimes appear twice?**
Sophtron's directory can list one bank under two names (for example "X" and "X Bank"); linking
the same login through each creates two connections. Aegis de-duplicates accounts, but only
one of them will keep refreshing. The API could not delete a connection that only exists in
the v1 model; remove it in Sophtron or through their support.

**How does someone who doesn't code install Aegis?**
The Claude Desktop bundle: one `.mcpb` file they double-click. Claude Desktop installs it,
fetches its dependencies with uv (no Python needed), and shows a settings screen with a folder
picker for statements and an optional, masked API key. Bank linking through Sophtron is not in
the bundle: the connect page uses the developer's own Sophtron keys, so it is a developer setup.

**What if users don't want to export statements?**
Today: auto-import from Downloads (download from the bank as usual, nothing else), the
`aegis-import` command, or drag-and-drop. A hosted "Connect your bank" flow would remove the
download step but needs a server holding aggregator secrets, which makes Aegis a processor of
bank data. That is deliberately not part of Aegis today.

**Why did "Other" used to be half of spending?**
The original ten categories had no place for medical bills, bank fees or paid services, so
those fell into "Other" (49% of one real 90-day window). 0.3.0 added Health, Fees and Personal
Services, and uses the bank's own category label before any model. Same data: 0% Other.

**Why was the first question slow, and why is it fast now?**
Each unrecognized merchant used to get its own LLM call, one after another (111 s for about
100 real transactions; the host gave up waiting). Now the bank's labels resolve most of them
for free, the rest run in parallel, and answers are remembered on disk: 3.6 s cold, 1.2 s after.

**Which accounts does the analysis cover?**
Credit cards. Checking and savings appear with balances, but their transactions are not in
spending answers or the daily refresh by default.

**How do I demo without showing my real finances?**
Use demo mode: `scripts/run_app.py --demo` for the web app, or the **aegis-demo** MCP server
(registered with `AEGIS_DEMO_SAMPLE=1`) inside Claude. It forces the bundled sample, hides real
statement file names, and uses a separate sample-only search index.

**Do corrections become test cases, and can accuracy slip back unnoticed?**
Yes, they become test cases. The daily job re-scores all of them and alerts once if accuracy drops more
than 5 points. Retraining is judged only on merchants that appear in no correction, because testing on the
corrected items would measure memory; a model that does worse there is discarded. Your labels are private,
so public CI uses the sample set instead.

**Is it safe to demo the feedback loop (correct → retrain)?**
Yes, in demo mode. Corrections, the golden set and the retrained model are written to separate
`private/demo/` and `artifacts/demo/` folders, so sample merchants never mix into your real
labelled data or model. Metrics records are tagged with `data_source`, and the drift monitor only
compares runs on the same source.

**Why does each data source have its own search index?**
The chat's semantic search keeps an index on disk. It used to be one shared index, reused
whatever the data source, so a sample demo could have searched real transactions built into it
earlier, and the index never caught up with new data. Now there is one index per data source,
stamped with a fingerprint of its data and rebuilt when that changes; the old shared index is
deleted on first use.

**Why didn't Claude see Aegis after `claude mcp add`?**
`claude mcp add` registers a server for the folder it is run in, by default. A Claude session
started in a different folder (even the parent) won't see it. Register it from the folder you
start Claude in, then restart Claude or use `/mcp` → Reconnect; a running session only loads
servers at start.

## Product and positioning

**Why "a private money assistant that shows its work"?**
Major assistants now ship finance features, and local tools and price alerts already exist, so the message leads
with trust: code does the math, accuracy is measured on data the model has not seen, and corrections stick.
"Autonomous" is avoided because Aegis reports; it does not act.

**What is on the landing page, and what is the message?**
`site/`: "Ask Claude where your money goes", the 86-second feature video, how it works, what leaves your
computer, how to check its work, a full feature list, an FAQ and a privacy policy. It leads
with trust because local tools and price-increase detection already exist elsewhere.

**Does my data really stay on my computer?**
The statement files do. The assistant's model sees the results it asks for (totals, transactions).
With an OpenAI key, Aegis also sends OpenAI the text of PDF statements, unknown merchant names and
up to three sample rows of unfamiliar CSVs, with card numbers masked. With bank sync, data passes
through Sophtron. With neither, Aegis itself sends nothing.

**What does each answer cost?**
In MCP mode, $0 to the operator: the user's assistant does the reasoning. LLM fallback for
categorization: about $0.000025 per unknown merchant. Built-in chat: about $0.0027 per
question on `gpt-6.1-terra` (measured, including the streamed answer).
