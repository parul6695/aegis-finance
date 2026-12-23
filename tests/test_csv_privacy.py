"""Raw CSV rows used for LLM header mapping must be redacted first (regression)."""
import json
from types import SimpleNamespace

from aegis.sources import csv_mapper


class Capture:
    def __init__(self):
        self.sent = ""
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kw):
        self.sent = json.dumps(kw["messages"])
        msg = SimpleNamespace(content='{"date": null, "description": null, "amount": null, "source_category": null}')
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


def test_card_numbers_never_reach_the_llm(monkeypatch):
    monkeypatch.setattr(csv_mapper, "log_llm_call", lambda *a, **k: 0.0)
    c = Capture()
    rows = [{"Posted On": "2026-01-02", "Payee": "NETFLIX CARD 4111111111111234", "Debit/Credit": "-15.49"}]
    csv_mapper._llm_map(c, list(rows[0]), rows)
    assert "4111111111111234" not in c.sent
    assert "1234" in c.sent  # last four kept, as everywhere else
