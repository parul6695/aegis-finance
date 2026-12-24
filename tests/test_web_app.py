"""The web app for someone who just installed it: no key, a bad key, their own statement."""
import pytest

from aegis import app
from aegis.chat import agent


def _answer(monkeypatch, client, error=None):
    monkeypatch.setattr(agent, "get_client", lambda: client)
    if error:
        def fail(*a):
            raise error
            yield
        monkeypatch.setattr(agent, "_respond", fail)
    return list(agent.respond("hi", []))[-1]


def test_no_key_message_offers_claude_and_names_the_env_file(monkeypatch):
    text = _answer(monkeypatch, None)
    assert "Claude" in text and "OPENAI_API_KEY=your-key" in text and ".env" in text


@pytest.mark.parametrize("error, expected", [
    (type("AuthenticationError", (Exception,), {})("bad"), "did not accept your API key"),
    (Exception("Error code: 429 insufficient_quota"), "no credit left"),
    (type("APIConnectionError", (Exception,), {})("down"), "internet connection"),
])
def test_ai_failures_are_explained_in_plain_words(monkeypatch, error, expected):
    assert expected in _answer(monkeypatch, object(), error)


def test_header_says_your_statements_when_they_are_in_use(monkeypatch):
    from aegis import analysis, config

    monkeypatch.setattr(config, "DEMO_SAMPLE", False)
    monkeypatch.setattr(analysis, "data_source", lambda: "statements")
    assert "Your statements" in app._badges_html() and "Sample data" not in app._badges_html()
