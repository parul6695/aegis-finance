"""Model plumbing: swapping models must be config-only and fail safe."""
from types import SimpleNamespace

import pytest

from aegis import llm
from aegis.observability import cost


class FakeCompletions:
    """Records calls; optionally rejects `temperature` like newer reasoning models do."""

    def __init__(self, reject_temperature=False, error="Unsupported value: 'temperature' does not support 0.2"):
        self.reject_temperature = reject_temperature
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.reject_temperature and "temperature" in kwargs:
            raise ValueError(self.error)
        return "ok"


def _client(completions):
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


@pytest.fixture(autouse=True)
def _reset_compat_memory():
    llm._NO_TEMPERATURE.clear()
    llm._NO_REASONING_WITH_TOOLS.clear()
    yield
    llm._NO_TEMPERATURE.clear()
    llm._NO_REASONING_WITH_TOOLS.clear()


# Real error strings returned by the OpenAI API on 2026-12-10.
TOOLS_ERR = ("Function tools with reasoning_effort are not supported for gpt-6-luna in "
             "/v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort to 'none'.")
NO_NONE_ERR = ("Unsupported value: 'reasoning_effort' does not support 'none' with this model. "
               "Supported values are: 'low', 'medium', 'high', and 'xhigh'.")


class ReasoningModel:
    """Mimics gpt-6 behavior: rejects temperature, and tools unless reasoning is off."""

    def __init__(self, allows_none=True):
        self.allows_none = allows_none
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if "temperature" in kw:
            raise ValueError("Unsupported value: 'temperature' does not support 0.2")
        if kw.get("tools") and kw.get("reasoning_effort") != "none":
            raise ValueError(TOOLS_ERR)
        if kw.get("reasoning_effort") == "none" and not self.allows_none:
            raise ValueError(NO_NONE_ERR)
        return "ok"


def test_tool_calls_on_reasoning_model_get_reasoning_turned_off():
    c = ReasoningModel()
    tools = [{"type": "function"}]
    assert llm.chat_completion(_client(c), model="luna", temperature=0.2, messages=[], tools=tools) == "ok"
    assert c.calls[-1]["reasoning_effort"] == "none" and "temperature" not in c.calls[-1]
    # Remembered: the next tool call succeeds on the first try.
    n = len(c.calls)
    llm.chat_completion(_client(c), model="luna", temperature=0.2, messages=[], tools=tools)
    assert len(c.calls) == n + 1


def test_reasoning_stays_on_for_calls_without_tools():
    c = ReasoningModel()
    llm.chat_completion(_client(c), model="luna", temperature=0.2, messages=[], tools=[{"type": "function"}])
    llm.chat_completion(_client(c), model="luna", temperature=0.2, messages=[])
    assert "reasoning_effort" not in c.calls[-1]


def test_model_that_needs_responses_api_fails_with_a_clear_error():
    c = ReasoningModel(allows_none=False)
    with pytest.raises(llm.ModelNeedsResponsesAPI, match="Responses"):
        llm.chat_completion(_client(c), model="sol", messages=[], tools=[{"type": "function"}])


def test_blank_env_values_fall_back_to_defaults(monkeypatch):
    # .env.example ships `AEGIS_CHEAP_MODEL=` blank; that must mean "use the default".
    import importlib

    from aegis import config

    monkeypatch.setenv("AEGIS_CHEAP_MODEL", "")
    monkeypatch.setenv("AEGIS_SMART_MODEL", "")
    importlib.reload(config)
    try:
        assert config.CHEAP_MODEL and config.SMART_MODEL and config.JUDGE_MODEL != config.SMART_MODEL
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_temperature_is_sent_to_models_that_accept_it():
    c = FakeCompletions()
    assert llm.chat_completion(_client(c), model="m", temperature=0.2, messages=[]) == "ok"
    assert c.calls == [{"model": "m", "temperature": 0.2, "messages": []}]


def test_model_rejecting_temperature_is_retried_then_remembered():
    c = FakeCompletions(reject_temperature=True)
    assert llm.chat_completion(_client(c), model="reasoner", temperature=0.2, messages=[]) == "ok"
    assert len(c.calls) == 2 and "temperature" not in c.calls[1]
    # Second call skips the doomed attempt entirely.
    llm.chat_completion(_client(c), model="reasoner", temperature=0.2, messages=[])
    assert len(c.calls) == 3 and "temperature" not in c.calls[2]


def test_unrelated_errors_are_not_swallowed():
    c = FakeCompletions(reject_temperature=True, error="rate limit exceeded")
    with pytest.raises(ValueError, match="rate limit"):
        llm.chat_completion(_client(c), model="m", temperature=0, messages=[])


def test_no_call_site_bypasses_the_wrapper():
    from pathlib import Path

    pkg = Path(llm.__file__).parent
    offenders = [
        str(p.relative_to(pkg))
        for p in pkg.rglob("*.py")
        if p.name != "llm.py" and "chat.completions.create(" in p.read_text()
    ]
    assert offenders == [], f"call chat_completion() instead in: {offenders}"


def test_known_model_is_priced_with_or_without_provider_prefix():
    assert cost.is_priced("gpt-4o-mini")
    assert cost.price("openai/gpt-4o-mini", 1_000_000, 0) == cost.price("gpt-4o-mini", 1_000_000, 0) > 0


def test_unknown_model_is_flagged_unpriced_not_silently_free(monkeypatch, tmp_path):
    monkeypatch.setattr(cost, "_LLM_CALLS_FILE", tmp_path / "calls.jsonl")
    usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=500)
    cost.log_llm_call("t", "brand-new-model", usage)
    cost.log_llm_call("t", "gpt-4o-mini", usage)
    assert cost.unpriced_calls() == 1
    [unknown, known] = cost.read_llm_calls()
    assert unknown["priced"] is False and known["priced"] is True


def test_old_unpriced_calls_are_costed_once_the_model_has_a_price(monkeypatch, tmp_path):
    monkeypatch.setattr(cost, "_LLM_CALLS_FILE", tmp_path / "calls.jsonl")
    cost.log_llm_call("t", "brand-new-model", SimpleNamespace(prompt_tokens=1000, completion_tokens=500))
    assert (cost.unpriced_calls(), cost.total_spend()) == (1, 0)
    monkeypatch.setitem(cost.PRICING, "brand-new-model", {"input": 1.0, "output": 2.0})
    assert (cost.unpriced_calls(), cost.total_spend()) == (0, 0.002)


def test_crew_model_comes_from_config_not_yaml(monkeypatch):
    from pathlib import Path

    # CrewAI lives in its own environment (crew-requirements.txt: it needs mcp<2), so this
    # runs in CI's crew job and is skipped in the main test environment.
    pytest.importorskip("crewai")
    # CrewAI's LLM validates that a key exists at construction (no call is made).
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")

    from aegis.config import CREW_MODEL
    from aegis.crew import finance_crew

    yaml_text = (Path(finance_crew.__file__).parent / "config" / "agents.yaml").read_text()
    assert "llm:" not in yaml_text
    assert finance_crew.crew_llm().model.endswith(CREW_MODEL.split("/", 1)[-1])


def test_judge_records_whether_it_graded_its_own_model(monkeypatch):
    from aegis.eval import metrics

    class FakeClient:
        def __init__(self):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            msg = SimpleNamespace(content='{"score": 4, "rationale": "fine"}')
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)

    monkeypatch.setattr(metrics, "get_client", lambda: FakeClient())
    monkeypatch.setattr(metrics, "JUDGE_MODEL", "judge-x")
    monkeypatch.setattr(metrics, "SMART_MODEL", "writer-y")
    monkeypatch.setattr(metrics, "log_llm_call", lambda *a, **k: 0.0)
    out = metrics.llm_judge_summary("You could save $5.", [])
    assert out["score"] == 4 and out["judge_model"] == "judge-x" and out["self_judged"] is False


def test_crewai_telemetry_is_off_by_default(monkeypatch):
    import importlib
    import os

    monkeypatch.delenv("CREWAI_DISABLE_TELEMETRY", raising=False)
    import aegis.crew

    importlib.reload(aegis.crew)
    assert os.environ["CREWAI_DISABLE_TELEMETRY"] == "true"



def test_api_style_auto_uses_responses_only_for_openai_direct(monkeypatch):
    from aegis import config

    monkeypatch.setattr(config, "API_STYLE", "auto")
    monkeypatch.setattr(config, "LLM_BASE_URL", None)
    assert config.uses_responses_api() is True
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://localhost:11434/v1")  # Ollama
    assert config.uses_responses_api() is False
    monkeypatch.setattr(config, "API_STYLE", "responses")
    assert config.uses_responses_api() is True


class SchemaPicky:
    """A server that rejects strict json_schema output (like some local/gateway servers)."""

    def __init__(self):
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if kw.get("response_format", {}).get("type") == "json_schema":
            raise ValueError("response_format type 'json_schema' is not supported by this server")
        return "ok"


def test_strict_schema_falls_back_to_json_mode_and_remembers():
    llm._NO_JSON_SCHEMA.clear()
    c = SchemaPicky()
    fmt = llm.json_schema_format("x", {"type": "object", "properties": {}, "required": [], "additionalProperties": False})
    assert llm.chat_completion(_client(c), model="local", response_format=fmt, messages=[]) == "ok"
    assert c.calls[-1]["response_format"] == {"type": "json_object"}
    llm.chat_completion(_client(c), model="local", response_format=fmt, messages=[])
    assert len(c.calls) == 3  # second call went straight to json_object
    llm._NO_JSON_SCHEMA.clear()


def _assert_strict(schema, path="$"):
    """OpenAI strict mode: every object lists all properties as required, no extras."""
    if schema.get("type") == "object" or "properties" in schema:
        assert schema.get("additionalProperties") is False, path
        assert set(schema.get("required", [])) == set(schema["properties"]), path
        for k, v in schema["properties"].items():
            _assert_strict(v, f"{path}.{k}")
    if "items" in schema:
        _assert_strict(schema["items"], f"{path}[]")


def test_shipped_output_schemas_are_strict_mode_valid():
    from aegis.ingestion.categorizer import CATEGORY_SCHEMA
    from aegis.models import CATEGORIES
    from aegis.sources.pdf_source import TRANSACTIONS_SCHEMA

    from aegis.eval.metrics import JUDGE_SCHEMA

    _assert_strict(CATEGORY_SCHEMA)
    _assert_strict(TRANSACTIONS_SCHEMA)
    _assert_strict(JUDGE_SCHEMA)
    assert CATEGORY_SCHEMA["properties"]["category"]["enum"] == CATEGORIES
