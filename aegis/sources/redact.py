"""PII redaction for real financial data.

Real statements can contain card/account numbers in the description or metadata.
We strip them BEFORE anything is stored or sent to an LLM API — the "ship AI in a
regulated environment" requirement. Card numbers keep only the last 4 digits.
"""
from __future__ import annotations

import re

# Grouped card, e.g. "4147 2012 3456 7890" or "4147-2012-3456-7890".
# Separators are only allowed BETWEEN 4-digit groups, so this never bleeds into a
# trailing amount like "... 7890 10.99".
_CARD_GROUPED_RE = re.compile(r"\b(?:\d{4}[ -]){3}\d{4}\b")
# Contiguous 12-19 digit PAN, e.g. "4147201234567890".
_CARD_PLAIN_RE = re.compile(r"\b\d{12,19}\b")
# Other long digit runs (account/reference numbers): 9-11 digits.
_LONG_NUM_RE = re.compile(r"\b\d{9,11}\b")


def _mask_card(m: re.Match) -> str:
    digits = re.sub(r"\D", "", m.group())
    return f"****{digits[-4:]}"


def redact_text(text: str) -> str:
    text = _CARD_GROUPED_RE.sub(_mask_card, text)
    text = _CARD_PLAIN_RE.sub(_mask_card, text)
    text = _LONG_NUM_RE.sub("[REDACTED]", text)
    return text


def contains_pii(text: str) -> bool:
    return bool(
        _CARD_GROUPED_RE.search(text)
        or _CARD_PLAIN_RE.search(text)
        or _LONG_NUM_RE.search(text)
    )
