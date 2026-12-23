"""The chat agent must cost every LLM call, including the streamed final answer."""
from types import SimpleNamespace

from aegis.chat import agent


def _msg(content="", tool_calls=None):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=tool_calls))],
                           usage=SimpleNamespace(prompt_tokens=600, completion_tokens=30))


def _chunk(text=None, usage=None):
    choices = [SimpleNamespace(delta=SimpleNamespace(content=text))] if text is not None else []
    return SimpleNamespace(choices=choices, usage=usage)


class FakeClient:
    def __init__(self, reject_stream_options=False):
        self.reject = reject_stream_options
        self.chat = SimpleNamespace(completions=self)
        self.stream_kwargs = None

    def create(self, **kw):
        if not kw.get("stream"):
            return _msg("ready")  # routing call: no tool calls -> go straight to answer
        if self.reject and "stream_options" in kw:
            raise ValueError("Unrecognized request argument supplied: stream_options")
        self.stream_kwargs = kw
        usage = SimpleNamespace(prompt_tokens=1200, completion_tokens=150) if "stream_options" in kw else None
        return iter([_chunk("You spent "), _chunk("$339.97."), _chunk(usage=usage)])


def _run(monkeypatch, client, responses_api=False):
    logged = []
    monkeypatch.setattr(agent, "uses_responses_api", lambda: responses_api)
    monkeypatch.setattr(agent, "get_client", lambda: client)
    monkeypatch.setattr(agent, "log_llm_call", lambda name, model, usage: logged.append((name, usage)))
    *_, final = agent.respond("total?", [])
    return final, logged


def test_streamed_answer_is_costed(monkeypatch):
    final, logged = _run(monkeypatch, FakeClient())
    assert final.endswith("You spent $339.97.")
    names = [n for n, _ in logged]
    assert names == ["chat.route", "chat.answer"]
    assert logged[-1][1].prompt_tokens == 1200


def test_provider_without_stream_options_still_answers(monkeypatch):
    final, logged = _run(monkeypatch, FakeClient(reject_stream_options=True))
    assert final.endswith("You spent $339.97.")
    assert [n for n, _ in logged] == ["chat.route"]  # answer cost unknown, not faked as $0


# --- Responses API path (default when talking to OpenAI directly) ---------------------------

def _usage(i, o):
    return SimpleNamespace(input_tokens=i, output_tokens=o)


class FakeResponses:
    """Turn 1 asks for spending_summary; the final streamed turn answers from its output."""

    def __init__(self):
        self.responses = self
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if kw.get("stream"):
            return iter([
                SimpleNamespace(type="response.output_text.delta", delta="You spent "),
                SimpleNamespace(type="response.output_text.delta", delta="$339.97."),
                SimpleNamespace(type="response.completed", response=SimpleNamespace(usage=_usage(900, 40))),
            ])
        if len(self.calls) == 1:
            fc = SimpleNamespace(type="function_call", name="spending_summary", arguments="{}", call_id="c1")
            return SimpleNamespace(output=[SimpleNamespace(type="reasoning"), fc], usage=_usage(600, 30), output_text="")
        return SimpleNamespace(output=[SimpleNamespace(type="message")], usage=_usage(700, 10), output_text="ok")


def test_responses_path_runs_tools_streams_and_costs_every_call(monkeypatch, statements_dir):
    client = FakeResponses()
    final, logged = _run(monkeypatch, client, responses_api=True)
    assert final.endswith("You spent $339.97.") and "spending_summary" in final
    assert [n for n, _ in logged] == ["chat.route", "chat.route", "chat.answer"]
    # The tool result went back as a function_call_output for the model's call_id ...
    sent = client.calls[1]["input"]
    outputs = [i for i in sent if isinstance(i, dict) and i.get("type") == "function_call_output"]
    assert outputs and outputs[0]["call_id"] == "c1" and '"total_spend"' in outputs[0]["output"]
    # ... and no temperature is ever sent on this API (reasoning models reject it).
    assert all("temperature" not in c for c in client.calls)
    assert client.calls[-1]["tool_choice"] == "none"


def test_responses_usage_is_costed_like_chat_usage(monkeypatch, tmp_path):
    from aegis.observability import cost

    monkeypatch.setattr(cost, "_LLM_CALLS_FILE", tmp_path / "c.jsonl")
    cost.log_llm_call("t", "gpt-6-luna", _usage(1_000_000, 0))
    assert cost.read_llm_calls()[0]["prompt_tokens"] == 1_000_000
    assert cost.read_llm_calls()[0]["cost_usd"] == 0.10
