"""Aegis MCP client — an LLM agent that consumes the Aegis MCP server's tools.

Spawns `aegis.mcp.server` over stdio, discovers its tools, hands their schemas to
the model, and runs a tool-calling loop so the agent can autonomously pull live
balances, scan for leaks, and answer questions like "should I pay my statement now?".
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aegis.config import SMART_MODEL, get_client, uses_responses_api
from aegis.llm import chat_completion, function_calls, responses_create, to_responses_tools
from aegis.observability.cost import log_llm_call

for _n in ("httpx", "openai"):
    logging.getLogger(_n).setLevel(logging.WARNING)

_SYSTEM = (
    "You are Aegis, a private personal-finance guardian. Answer the user's question "
    "using ONLY the MCP tools provided — never invent balances, dates, or dollar amounts. "
    "Typical flow for 'should I pay?': call list_accounts (balance + days_until_due), "
    "scan_for_leaks (disputes to resolve before paying), and spending_summary for context. "
    "Then give a clear recommendation: pay now / pay after disputing X / etc., with the key "
    "numbers and any due-date urgency. Be concise and concrete."
)


def _tools_to_openai(mcp_tools) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.input_schema or {"type": "object", "properties": {}},
            },
        }
        for t in mcp_tools
    ]


def _server_params() -> StdioServerParameters:
    # Reuse the current interpreter (uv venv) and pass env so the server sees API keys.
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "aegis.mcp.server"],
        env=dict(os.environ),
    )


async def _run(question: str, max_steps: int = 8, verbose: bool = True) -> str:
    client = get_client()
    if client is None:
        return "No OpenAI client configured (set OPENAI_API_KEY)."

    async with stdio_client(_server_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = _tools_to_openai(listed.tools)
            if verbose:
                print(f"[mcp] connected — tools: {', '.join(t.name for t in listed.tools)}\n")

            messages: list[dict] = [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": question},
            ]

            if uses_responses_api():
                return await _loop_responses(client, session, messages, tools, max_steps, verbose)

            for _ in range(max_steps):
                # Chat Completions path only (local/gateway endpoints, or AEGIS_API_STYLE=chat). Those models
                # accept temperature and a low value keeps answers consistent; llm.chat_completion drops it
                # automatically for models that reject it. The Responses API path never sends temperature.
                resp = chat_completion(client, 
                    model=SMART_MODEL, temperature=0.2, messages=messages, tools=tools,
                )
                log_llm_call("mcp.agent", SMART_MODEL, resp.usage)
                msg = resp.choices[0].message

                if not msg.tool_calls:
                    return (msg.content or "").strip()

                messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                )
                for tc in msg.tool_calls:
                    args = json.loads(tc.function.arguments or "{}")
                    if verbose:
                        print(f"[mcp] -> {tc.function.name}({args})")
                    text = await _call_tool(session, tc.function.name, args)
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})

            return "Stopped after max steps without a final answer."


async def _call_tool(session, name: str, args: dict) -> str:
    # SDK 2.x takes plain seconds here (1.x took a timedelta).
    result = await session.call_tool(name, args, read_timeout_seconds=180.0)
    text = "\n".join(c.text for c in result.content if getattr(c, "text", None))
    return text or "(no output)"


async def _loop_responses(client, session, messages, tools, max_steps: int, verbose: bool) -> str:
    """Tool loop on OpenAI's Responses API (reasoning stays on during tool calls)."""
    items: list = list(messages)
    rtools = to_responses_tools(tools)
    for _ in range(max_steps):
        resp = responses_create(client, model=SMART_MODEL, input=items, tools=rtools)
        log_llm_call("mcp.agent", SMART_MODEL, resp.usage)
        calls = function_calls(resp)
        if not calls:
            return (resp.output_text or "").strip()
        items += list(resp.output)
        for fc in calls:
            args = json.loads(fc.arguments or "{}")
            if verbose:
                print(f"[mcp] -> {fc.name}({args})")
            items.append({"type": "function_call_output", "call_id": fc.call_id,
                          "output": await _call_tool(session, fc.name, args)})
    return "Stopped after max steps without a final answer."


def ask(question: str, verbose: bool = True) -> str:
    return asyncio.run(_run(question, verbose=verbose))
