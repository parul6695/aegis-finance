"""OpenTelemetry tracing with the GenAI semantic conventions: opt-in, metadata only.

What gets traced
- Every LLM call (via aegis/llm.py): a CLIENT span named "chat <model>" with
  gen_ai.operation.name, gen_ai.provider.name, gen_ai.request.model, gen_ai.response.model,
  gen_ai.usage.input_tokens / output_tokens, plus aegis.cost_usd. Retries show up as
  separate spans with their error, so you can see a model rejecting a parameter.
- Every @trace pipeline step (aegis/observability/tracing.py) as a parent span, so an LLM
  call nests under the step that made it (e.g. ingestion.categorize -> chat gpt-6-luna).

Privacy (this is a finance app)
- Spans carry METADATA ONLY: model names, token counts, latency, cost, errors. Prompts,
  responses, and transaction text are never recorded. The GenAI conventions allow capturing
  message content; Aegis deliberately does not.

Export is off unless you configure it with the standard OpenTelemetry variables:
    pip install "aegis-finance-mcp[otel]"
    OTEL_EXPORTER_OTLP_ENDPOINT=https://<collector>    # e.g. Langfuse's OTLP endpoint
    OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20<base64 public:secret>
    OTEL_SERVICE_NAME=aegis                             # optional
Without an endpoint, spans are no-ops (zero overhead) and the local JSONL logs in
artifacts/ remain the only record.
"""
from __future__ import annotations

import logging
import os

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

log = logging.getLogger(__name__)

tracer = trace.get_tracer("aegis")
_configured = False


def setup() -> bool:
    """Install an OTLP exporter if (and only if) an endpoint is configured. Idempotent."""
    global _configured
    if _configured:
        return True
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT") or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint or os.getenv("OTEL_SDK_DISABLED", "").lower() == "true":
        return False
    if not isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider):
        _configured = True  # the host application already set up OpenTelemetry: use theirs
        return True
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log.warning("OTEL_EXPORTER_OTLP_ENDPOINT is set but the exporter is missing: "
                    "pip install 'aegis-finance-mcp[otel]'")
        return False
    provider = TracerProvider(resource=Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "aegis")}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))  # reads endpoint + headers env
    trace.set_tracer_provider(provider)
    _configured = True
    return True


def _provider_name() -> str:
    from aegis.config import LLM_BASE_URL

    return "openai" if not LLM_BASE_URL else "openai_compatible"


def _usage_tokens(usage) -> tuple[int | None, int | None]:
    if usage is None:
        return None, None
    i = getattr(usage, "prompt_tokens", None) or getattr(usage, "input_tokens", None)
    o = getattr(usage, "completion_tokens", None) or getattr(usage, "output_tokens", None)
    return i, o


def _record_usage(span, model: str, usage, response_model: str | None = None) -> None:
    from aegis.observability.cost import price

    if response_model:
        span.set_attribute("gen_ai.response.model", response_model)
    i, o = _usage_tokens(usage)
    if i is not None:
        span.set_attribute("gen_ai.usage.input_tokens", int(i))
    if o is not None:
        span.set_attribute("gen_ai.usage.output_tokens", int(o))
    if i is not None or o is not None:
        span.set_attribute("aegis.cost_usd", price(model, int(i or 0), int(o or 0)))


def traced_llm_call(model: str, api: str, call, *, stream: bool = False):
    """Run `call()` inside a GenAI CLIENT span. Streams keep the span open until consumed."""
    span = tracer.start_span(
        f"chat {model}",
        kind=SpanKind.CLIENT,
        attributes={
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": _provider_name(),
            "gen_ai.request.model": model,
            "aegis.api": api,  # "chat_completions" or "responses"
        },
    )
    try:
        result = call()
    except Exception as exc:
        span.record_exception(exc)
        span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
        span.end()
        raise
    if stream:
        return _traced_stream(result, span, model)
    _record_usage(span, model, getattr(result, "usage", None), getattr(result, "model", None))
    span.end()
    return result


def _traced_stream(stream, span, model: str):
    """Pass chunks/events through untouched; pick up usage from the final one."""
    try:
        for item in stream:
            usage = getattr(item, "usage", None) or getattr(getattr(item, "response", None), "usage", None)
            if usage is not None:
                _record_usage(span, model, usage)
            yield item
    finally:
        span.end()
