"""One wrapper for every chat-completion call, so swapping models is config-only.

Newer models reject parameters older ones accepted, and the rules change every release.
Instead of hardcoding which model names support what (a list that goes stale), each
known incompatibility is detected from the provider's error, retried once with the fix,
and remembered for that model for the rest of the process:

1. `temperature` rejected (reasoning models, e.g. gpt-6-luna) -> resend without it.
2. Tool calls rejected while reasoning is on ("Function tools with reasoning_effort are
   not supported ... set reasoning_effort to 'none'", e.g. gpt-6 series on Chat
   Completions) -> resend tool-calling turns with reasoning_effort="none".

3. Strict JSON-schema output rejected (some local servers / gateways) -> resend with the
   looser `{"type": "json_object"}` mode. Callers still validate what comes back.

Models that can't do tool calls on Chat Completions at all (e.g. gpt-6.2-sol, which
needs the Responses API) still raise, with a clear message.

Known models can skip the failed first attempt via AEGIS_NO_TEMPERATURE_MODELS and
AEGIS_NO_REASONING_TOOL_MODELS (comma-separated).
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)


def _env_set(name: str) -> set[str]:
    return {m.strip() for m in os.getenv(name, "").split(",") if m.strip()}


_NO_TEMPERATURE: set[str] = _env_set("AEGIS_NO_TEMPERATURE_MODELS")
_NO_REASONING_WITH_TOOLS: set[str] = _env_set("AEGIS_NO_REASONING_TOOL_MODELS")
_NO_JSON_SCHEMA: set[str] = set()


def json_schema_format(name: str, schema: dict) -> dict:
    """A strict structured-output `response_format`: the reply must match `schema` exactly.

    Strict mode needs every property listed in `required` and `additionalProperties: false`
    on every object; the schemas passed in here follow that.
    """
    return {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}


def _rejects_json_schema(exc: Exception) -> bool:
    msg = str(exc).lower()
    return ("json_schema" in msg or "response_format" in msg) and any(
        w in msg for w in ("unsupported", "not support", "invalid", "unrecognized", "unknown")
    )


def to_responses_tools(chat_tools: list[dict]) -> list[dict]:
    """Chat Completions tool schemas -> Responses API schemas (the function fields are flat)."""
    return [{"type": "function", **t["function"]} for t in chat_tools]


def responses_create(client, **kwargs):
    """`client.responses.create(...)`: the single seam for Responses API calls.

    No `temperature` is ever sent here: reasoning models reject it, and on this API the
    reasoning effort, not temperature, is the knob that matters.
    """
    from aegis.observability.otel import traced_llm_call

    return traced_llm_call(kwargs.get("model", "?"), "responses",
                           lambda: client.responses.create(**kwargs), stream=bool(kwargs.get("stream")))


def function_calls(response) -> list:
    """The tool calls a Responses API turn asked for (empty list = the model answered)."""
    return [item for item in response.output if getattr(item, "type", None) == "function_call"]


def _rejects_temperature(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "temperature" in msg and any(w in msg for w in ("unsupported", "not support", "only the default", "invalid"))


def _rejects_tools_with_reasoning(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "function tools" in msg and "reasoning_effort" in msg and "'none'" in msg


class ModelNeedsResponsesAPI(RuntimeError):
    """The model can't do tool calls on Chat Completions; Aegis doesn't use /v1/responses yet."""


def _prepare(model: str, kwargs: dict, temperature: float | None) -> dict:
    call = dict(kwargs, model=model)
    if temperature is not None and model not in _NO_TEMPERATURE:
        call["temperature"] = temperature
    if call.get("tools") and model in _NO_REASONING_WITH_TOOLS:
        call["reasoning_effort"] = "none"
    if (call.get("response_format") or {}).get("type") == "json_schema" and model in _NO_JSON_SCHEMA:
        call["response_format"] = {"type": "json_object"}
    return call


def _create(client, call: dict):
    """One Chat Completions attempt, traced (a rejected attempt shows as an error span)."""
    from aegis.observability.otel import traced_llm_call

    return traced_llm_call(call["model"], "chat_completions",
                           lambda: client.chat.completions.create(**call), stream=bool(call.get("stream")))


def chat_completion(client, *, model: str, temperature: float | None = None, **kwargs):
    """`client.chat.completions.create(...)`, tolerant of known model incompatibilities.

    Returns exactly what the SDK returns (a response, or a stream when stream=True).
    """
    for _ in range(4):  # at most one retry per known incompatibility
        call = _prepare(model, kwargs, temperature)
        try:
            return _create(client, call)
        except Exception as exc:  # noqa: BLE001 - SDK raises openai.BadRequestError; stay provider-agnostic
            if "temperature" in call and _rejects_temperature(exc):
                log.info("model %s rejects temperature; retrying without it", model)
                _NO_TEMPERATURE.add(model)
                continue
            if (call.get("response_format") or {}).get("type") == "json_schema" and _rejects_json_schema(exc):
                log.info("model %s rejects strict json_schema output; retrying with json_object", model)
                _NO_JSON_SCHEMA.add(model)
                continue
            if call.get("tools") and "reasoning_effort" not in call and _rejects_tools_with_reasoning(exc):
                log.info("model %s needs reasoning_effort=none for tool calls; retrying", model)
                _NO_REASONING_WITH_TOOLS.add(model)
                continue
            # Already retried with reasoning off and the model refuses that too (gpt-6.2-sol:
            # "'reasoning_effort' does not support 'none'"): tool calls need /v1/responses.
            if call.get("tools") and "reasoning_effort" in call and "reasoning_effort" in str(exc).lower():
                raise ModelNeedsResponsesAPI(
                    f"{model} cannot use tool calls via Chat Completions (it needs the Responses "
                    "API, not yet supported by Aegis). Use it only for non-tool roles "
                    "(AEGIS_CHEAP_MODEL / AEGIS_JUDGE_MODEL), or pick another AEGIS_SMART_MODEL."
                ) from exc
            raise
    return _create(client, _prepare(model, kwargs, temperature))
