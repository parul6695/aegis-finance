"""OpenTelemetry spans: GenAI conventions, retries visible, streams costed, no content leaks."""
from types import SimpleNamespace

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from aegis import llm
from aegis.observability import otel
from aegis.observability.tracing import trace as aegis_trace

_EXPORTER = InMemorySpanExporter()
_provider = TracerProvider()
_provider.add_span_processor(SimpleSpanProcessor(_EXPORTER))
trace.set_tracer_provider(_provider)  # process-wide; harmless for the other tests

SECRET = "WHOLE FOODS MKT #10234 AUSTIN TX card ****1234"


@pytest.fixture(autouse=True)
def _clean():
    _EXPORTER.clear()
    llm._NO_TEMPERATURE.clear()
    yield
    llm._NO_TEMPERATURE.clear()


class Fake:
    def __init__(self, reject_temperature=False, stream_chunks=None):
        self.reject = reject_temperature
        self.stream_chunks = stream_chunks
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kw):
        if self.reject and "temperature" in kw:
            raise ValueError("Unsupported value: 'temperature' does not support 0")
        if kw.get("stream"):
            return iter(self.stream_chunks)
        return SimpleNamespace(model=kw["model"] + "-2026", usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))


def _spans(name_prefix="chat"):
    return [s for s in _EXPORTER.get_finished_spans() if s.name.startswith(name_prefix)]


def test_llm_call_span_follows_genai_conventions():
    llm.chat_completion(Fake(), model="gpt-6-luna", temperature=0, messages=[{"role": "user", "content": SECRET}])
    [s] = _spans()
    a = s.attributes
    assert s.name == "chat gpt-6-luna" and s.kind == trace.SpanKind.CLIENT
    assert a["gen_ai.operation.name"] == "chat" and a["gen_ai.request.model"] == "gpt-6-luna"
    assert a["gen_ai.response.model"] == "gpt-6-luna-2026"
    assert a["gen_ai.usage.input_tokens"] == 100 and a["gen_ai.usage.output_tokens"] == 20
    assert a["aegis.cost_usd"] > 0 and a["aegis.api"] == "chat_completions"


def test_rejected_attempt_is_a_visible_error_span():
    llm.chat_completion(Fake(reject_temperature=True), model="m", temperature=0, messages=[])
    spans = _spans()
    assert len(spans) == 2
    assert spans[0].status.status_code == trace.StatusCode.ERROR
    assert spans[1].status.status_code != trace.StatusCode.ERROR


def test_stream_span_stays_open_until_consumed_and_records_final_usage():
    chunks = [SimpleNamespace(usage=None, choices=[]), SimpleNamespace(usage=SimpleNamespace(prompt_tokens=900, completion_tokens=40), choices=[])]
    stream = llm.chat_completion(Fake(stream_chunks=chunks), model="m", messages=[], stream=True)
    assert _spans() == []  # not finished while the answer is still streaming
    list(stream)
    [s] = _spans()
    assert s.attributes["gen_ai.usage.input_tokens"] == 900


def test_llm_spans_nest_under_the_pipeline_step():
    @aegis_trace("ingestion.categorize")
    def step():
        llm.chat_completion(Fake(), model="m", messages=[])

    step()
    [child] = _spans("chat")
    [parent] = _spans("ingestion.categorize")
    assert child.parent is not None and child.parent.span_id == parent.context.span_id


def test_spans_never_contain_prompt_or_transaction_text():
    llm.chat_completion(Fake(), model="m", temperature=0, messages=[{"role": "user", "content": SECRET}])
    for s in _EXPORTER.get_finished_spans():
        for v in s.attributes.values():
            assert "WHOLE FOODS" not in str(v) and "1234" not in str(v)


def test_export_is_off_without_an_endpoint(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    monkeypatch.setattr(otel, "_configured", False)
    assert otel.setup() is False
