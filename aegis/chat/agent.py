"""Streaming, function-calling chat agent for Aegis.

The model answers money questions using tools only — semantic transaction search
(Chroma RAG), spending summaries, the leak detectors, and account balances/due dates.
Tool calls are resolved first (shown as status), then the final answer is streamed.
"""
from __future__ import annotations

import json
import logging

from aegis import analysis
from aegis.config import AEGIS_HOME, SMART_MODEL, get_client, uses_responses_api
from aegis.llm import chat_completion, function_calls, responses_create, to_responses_tools
from aegis.observability.cost import log_llm_call
from aegis.rag import chroma_store
from aegis.safety import UNTRUSTED_NOTE, sanitize

for _n in ("httpx", "openai"):
    logging.getLogger(_n).setLevel(logging.WARNING)

INDEX_DAYS = 90

SYSTEM = (
    "You are Aegis, a personal-finance guardian. Answer ONLY from the tools — never invent "
    "balances, dates, merchants, or dollar amounts. Pick tools by intent:\n"
    "- category TOTALS ('how much on restaurants/groceries', 'where does my money go') -> "
    "spending_summary, then read the matching category from by_category. Our categories are: "
    "Groceries, Dining (restaurants/cafes/coffee), Transport, Travel, Subscription, "
    "Entertainment, Fitness, Shopping, Utilities, Other.\n"
    "- a SPECIFIC merchant or 'did I get charged by X?' -> search_transactions\n"
    "- duplicates, price hikes, wasted money -> scan_for_leaks\n"
    "- balances, what's owed, due dates, 'should I pay?' -> list_accounts\n"
    "Default every window to 90 days unless the user gives a different period. Remember a "
    "NEGATIVE credit-card balance is a credit (nothing owed). Be concise and concrete, cite the "
    "numbers you got from tools, and end with a short actionable takeaway. "
    "If a result's data_source is 'sample', say the figures are demo data. If a result has a "
    "data_warning, tell the user plainly before anything else (e.g. the bank feed stopped "
    "updating), and give latest_transaction_date. " + UNTRUSTED_NOTE
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_transactions",
            "description": "Semantic search over the user's transactions. Best for a specific merchant, "
                           "theme, or 'did I get charged by X?'. Returns matching transactions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to look for, e.g. 'coffee shops' or 'Netflix'"},
                    "k": {"type": "integer", "description": "How many results (default 6)"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "spending_summary",
            "description": "Total spend and a COMPLETE by-category breakdown over the last N days "
                           "(default 90). Use this for any 'how much did I spend on <category>' or "
                           "'where does my money go' question — it's the full total, not a sample.",
            "parameters": {"type": "object", "properties": {"days": {"type": "integer", "description": "Window in days (default 90)"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scan_for_leaks",
            "description": "Deterministic detectors: duplicate charges and subscription price hikes, with $ "
                           "impact, over the last N days (default 90 — use 90 unless the user asks otherwise).",
            "parameters": {"type": "object", "properties": {"days": {"type": "integer", "description": "Window in days (default 90)"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_accounts",
            "description": "Linked accounts with balance, amount_owed, due date, and days until due.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def ensure_index() -> int:
    """Build the Chroma index from the current window if it isn't there yet."""
    # Per data source, and rebuilt whenever the data changes (new statements, a refresh).
    return chroma_store.ensure(analysis.get_transactions(INDEX_DAYS), analysis.data_source())


def prewarm() -> None:
    """Pull + categorize + index once, so the first chat question is fast."""
    analysis.get_transactions(INDEX_DAYS)
    ensure_index()


def _search_transactions(args: dict) -> str:
    """Semantic search over transactions, returned as readable JSON rows.

    Each Chroma hit is {"text", "meta", "distance"}. We keep the meta fields
    (date, description, amount, category) and attach a 'similarity' score, which
    is friendlier than a raw distance (higher = closer; ~1.0 is a great match).
    """
    ensure_index()

    query_text = str(args.get("query", ""))
    # Default to 6 results; the `or 6` also guards against the model sending k=0/None.
    k = int(args.get("k", 6) or 6)
    hits = chroma_store.query(query_text, k, analysis.data_source())

    rows: list[dict] = []
    for hit in hits:
        row = dict(hit["meta"])  # date, description, amount, category
        row["similarity"] = round(1 - hit["distance"], 3)  # distance -> similarity
        rows.append(row)

    return json.dumps(rows, indent=2)


def _dispatch(name: str, args: dict) -> str:
    """Run a tool; its output is sanitized before it enters the model's context."""
    return json.dumps(sanitize(json.loads(_dispatch_raw(name, args))), indent=2)


def _dispatch_raw(name: str, args: dict) -> str:
    if name == "search_transactions":
        return _search_transactions(args)

    if name == "spending_summary":
        days = int(args.get("days", 90) or 90)
        summary = analysis.spending_summary(days)
        return json.dumps(summary, indent=2)

    if name == "scan_for_leaks":
        days = int(args.get("days", 90) or 90)
        leaks = analysis.scan_leaks(days)
        return json.dumps(leaks, indent=2)

    if name == "list_accounts":
        view = analysis.accounts_view()
        if not view:
            view = {"note": "no linked accounts; using sample data"}
        return json.dumps(view, indent=2, default=str)

    return json.dumps({"error": f"unknown tool {name}"})


def _short(args: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in args.items()) if args else ""


def _history_text(content) -> str:
    """Earlier chat turns as plain text.

    Gradio 6 passes history content as a list of parts (`[{"type": "text", "text": ...}]`)
    rather than a string. The Responses API rejects part type "text" (it wants input_text /
    output_text), so prior turns are flattened to text, which both APIs accept.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        return str(content.get("text") or "")
    if isinstance(content, list):
        return "\n".join(_history_text(p) for p in content).strip()
    return ""


def _env_file() -> str:
    from pathlib import Path

    return str(AEGIS_HOME / ".env").replace(str(Path.home()), "~")


def no_key_message() -> str:
    return (
        "**This chat needs an OpenAI API key.** You have two options:\n\n"
        "1. **Free:** ask your questions in Claude instead. Aegis works there with no key. "
        "[How to set it up](https://github.com/parul6695/aegis-finance/blob/main/docs/GETTING_STARTED.md)\n"
        f"2. **Use this chat:** create a key at [platform.openai.com](https://platform.openai.com/api-keys), add the "
        f"line `OPENAI_API_KEY=your-key` to the file `{_env_file()}`, then restart Aegis. OpenAI charges your account "
        "for each question.\n\n"
        "The **Review & correct** and **Add statements** tabs work without a key."
    )


def _llm_problem(exc: Exception) -> str:
    """Plain words for the failures a user can fix; the details go to the log."""
    text = str(exc).lower()
    if "insufficient_quota" in text or "exceeded your current quota" in text:
        why = "Your OpenAI account has no credit left. Add credit at platform.openai.com, then ask again."
    elif type(exc).__name__ == "AuthenticationError" or "invalid_api_key" in text:
        why = f"OpenAI did not accept your API key. Check `OPENAI_API_KEY` in `{_env_file()}`, then restart Aegis."
    elif type(exc).__name__ in ("APIConnectionError", "APITimeoutError"):
        why = "Could not reach the AI service. Check your internet connection, then ask again."
    else:
        why = "The AI service returned an error. Please try again."
    return f"**No answer this time.** {why}"


def respond(message: str, history: list[dict]):
    """Gradio ChatInterface generator (type='messages'). Yields progressive text."""
    client = get_client()
    if client is None:
        yield no_key_message()
        return
    try:
        yield from _respond(client, message, history)
    except Exception as exc:  # noqa: BLE001 - shown to the user in plain words
        logging.getLogger(__name__).warning("chat failed: %r", exc)
        yield _llm_problem(exc)


def _respond(client, message: str, history: list[dict]):

    messages: list[dict] = [{"role": "system", "content": SYSTEM}]
    for h in history or []:
        text = _history_text(h.get("content"))
        if h.get("role") in ("user", "assistant") and text:
            messages.append({"role": h["role"], "content": text})
    messages.append({"role": "user", "content": message})

    if uses_responses_api():
        yield from _respond_responses(client, messages)
        return

    status: list[str] = []
    for _ in range(6):
        # Chat Completions path only (local/gateway endpoints, or AEGIS_API_STYLE=chat). Those models
        # accept temperature and a low value keeps answers consistent; llm.chat_completion drops it
        # automatically for models that reject it. The Responses API path never sends temperature.
        resp = chat_completion(client, 
            model=SMART_MODEL, temperature=0.2, messages=messages, tools=TOOLS,
        )
        log_llm_call("chat.route", SMART_MODEL, resp.usage)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            break
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {"id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls
                ],
            }
        )
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            status.append(f"🔧 {tc.function.name}({_short(args)})")
            yield "\n".join(status)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": _dispatch(tc.function.name, args)})

    prefix = ("\n".join(status) + "\n\n") if status else ""
    stream = _open_answer_stream(client, messages)
    acc = ""
    usage = None
    for chunk in stream:
        # With include_usage, the final chunk has no choices and carries the token counts.
        if getattr(chunk, "usage", None):
            usage = chunk.usage
        delta = chunk.choices[0].delta.content or "" if chunk.choices else ""
        if delta:
            acc += delta
            yield prefix + acc
    # The streamed answer is usually the biggest call per question (it carries every tool
    # result as input), so it must be costed too, not just the routing calls above.
    if usage is not None:
        log_llm_call("chat.answer", SMART_MODEL, usage)
    else:
        logging.getLogger(__name__).warning(
            "provider returned no token usage for the streamed answer; its cost is not logged"
        )


def _open_answer_stream(client, messages: list[dict]):
    """Stream the final answer, asking the provider to report token usage at the end.

    Some OpenAI-compatible servers reject `stream_options`; fall back to a plain stream
    (the answer still works, only its cost goes unlogged).
    """
    # Chat Completions path only (local/gateway endpoints, or AEGIS_API_STYLE=chat). Those models
    # accept temperature and a low value keeps answers consistent; llm.chat_completion drops it
    # automatically for models that reject it. The Responses API path never sends temperature.
    kwargs = dict(model=SMART_MODEL, temperature=0.3, messages=messages, stream=True)
    try:
        return chat_completion(client, stream_options={"include_usage": True}, **kwargs)
    except Exception as exc:  # noqa: BLE001 - provider-specific 400
        if "stream_options" not in str(exc).lower():
            raise
        return chat_completion(client, **kwargs)


RESPONSES_TOOLS = to_responses_tools(TOOLS)


def _respond_responses(client, messages: list[dict]):
    """Same tool loop on OpenAI's Responses API (used when talking to OpenAI directly).

    Reasoning stays on during tool calls, and models that can't call tools on Chat
    Completions (e.g. gpt-6.2-sol) work. Usage arrives as input/output tokens, which
    log_llm_call understands.
    """
    items: list = list(messages)
    status: list[str] = []
    for _ in range(6):
        resp = responses_create(client, model=SMART_MODEL, input=items, tools=RESPONSES_TOOLS)
        log_llm_call("chat.route", SMART_MODEL, resp.usage)
        calls = function_calls(resp)
        if not calls:
            break
        items += list(resp.output)  # reasoning + function_call items must be passed back
        for fc in calls:
            args = json.loads(fc.arguments or "{}")
            status.append(f"🔧 {fc.name}({_short(args)})")
            yield "\n".join(status)
            items.append({"type": "function_call_output", "call_id": fc.call_id,
                          "output": _dispatch(fc.name, args)})

    prefix = ("\n".join(status) + "\n\n") if status else ""
    acc, usage = "", None
    # tool_choice="none": answer from the results gathered so far, no further tool calls.
    stream = responses_create(client, model=SMART_MODEL, input=items, tools=RESPONSES_TOOLS,
                              tool_choice="none", stream=True)
    for event in stream:
        if event.type == "response.output_text.delta":
            acc += event.delta
            yield prefix + acc
        elif event.type == "response.completed":
            usage = event.response.usage
    if usage is not None:
        log_llm_call("chat.answer", SMART_MODEL, usage)
