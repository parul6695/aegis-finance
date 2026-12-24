"""Map arbitrary CSV headers -> Aegis Transaction fields.

Every bank exports different column names ("Trans. Date", "Posting Date",
"Merchant", "Debit"...). Instead of hand-coding one parser per bank, we:

1. Try a deterministic alias table (fast, free, offline).
2. Fall back to an LLM for anything unresolved — the model reads the headers +
   a couple sample rows and returns the mapping as JSON.

This is the "AI-assisted schema mapping" pattern: cheap for the common case,
LLM-powered for the long tail.
"""
from __future__ import annotations

import json

from aegis.llm import chat_completion, json_schema_format
from aegis.observability.cost import log_llm_call

# our_field -> candidate source headers (lowercased, matched by substring)
_ALIASES: dict[str, list[str]] = {
    "date": ["trans. date", "transaction date", "posted date", "post date", "date"],
    "description": ["description", "merchant", "payee", "name", "details", "memo"],
    "amount": ["amount", "debit", "charge", "value", "transaction amount"],
    "source_category": ["category", "type"],
}

_REQUIRED = ("date", "description", "amount")


def _alias_map(headers: list[str]) -> dict[str, str | None]:
    lowered = {h.lower().strip(): h for h in headers}
    mapping: dict[str, str | None] = {}
    for field, candidates in _ALIASES.items():
        match = None
        for cand in candidates:
            for low, original in lowered.items():
                if cand == low or cand in low:
                    match = original
                    break
            if match:
                break
        mapping[field] = match
    return mapping


def map_columns(headers: list[str], sample_rows: list[dict] | None = None) -> dict[str, str | None]:
    """Return {our_field: source_header_or_None}."""
    mapping = _alias_map(headers)
    if all(mapping.get(f) for f in _REQUIRED):
        return mapping

    client = get_client_safe()
    if client is None:
        return mapping  # best-effort; caller validates required fields

    try:
        llm = _llm_map(client, headers, sample_rows or [])
    except Exception:  # noqa: BLE001 - bad key or offline: keep what the alias table found
        return mapping
    # LLM only fills the gaps the alias table missed.
    for field in _ALIASES:
        if not mapping.get(field) and llm.get(field) in headers:
            mapping[field] = llm[field]
    return mapping


def get_client_safe():
    from aegis.config import get_client

    return get_client()


def _llm_map(client, headers: list[str], sample_rows: list[dict]) -> dict[str, str]:
    from aegis.config import CHEAP_MODEL

    # Redact BEFORE the LLM sees anything: these are raw rows, read before the main
    # pipeline's redaction runs, and they can hold card or account numbers.
    from aegis.sources.redact import redact_text

    safe_rows = [{k: redact_text(str(v)) for k, v in row.items()} for row in sample_rows[:3]]
    preview = json.dumps(safe_rows, default=str)
    # Each canonical field must be one of THIS file's headers, or null: the enum makes an
    # invented column name impossible.
    column = {"type": ["string", "null"], "enum": [*headers, None]}
    fields = ("date", "description", "amount", "source_category")
    schema = {"type": "object", "properties": {f: column for f in fields},
              "required": list(fields), "additionalProperties": False}
    resp = chat_completion(client, 
        model=CHEAP_MODEL,
        temperature=0,
        response_format=json_schema_format("csv_column_mapping", schema),
        messages=[
            {
                "role": "system",
                "content": (
                    "Map a bank CSV's columns to a canonical schema. "
                    "Return JSON with keys date, description, amount, source_category. "
                    "Each value must be one of the given headers, or null if absent. "
                    "amount = the signed transaction amount column."
                ),
            },
            {
                "role": "user",
                "content": f"Headers: {headers}\nSample rows: {preview}",
            },
        ],
    )
    log_llm_call("sources.map_columns", CHEAP_MODEL, resp.usage)
    try:
        return json.loads(resp.choices[0].message.content)
    except json.JSONDecodeError:
        return {}
