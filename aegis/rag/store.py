"""A tiny JSON-backed vector store — no chromadb dependency for Phase 1.

Embeds each transaction, persists vectors to artifacts/rag_store.json, and does
pure-Python cosine search. Phase 2 swaps this for Chroma; the interface stays.
If OPENAI_API_KEY is unset, embeddings fall back to a deterministic hash vector
so the pipeline still runs offline.
"""
from __future__ import annotations

import json
import math

from aegis.config import ARTIFACTS_DIR, EMBED_MODEL, get_client
from aegis.models import Transaction
from aegis.observability.tracing import trace

_STORE_FILE = ARTIFACTS_DIR / "rag_store.json"
_DIM = 256


# def _fallback_embed(text: str) -> list[float]:
#     """Deterministic offline embedding: hash tokens into a fixed-size bag vector."""
#     vec = [0.0] * _DIM
#     for tok in text.lower().split():
#         h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
#         vec[h % _DIM] += 1.0
#     norm = math.sqrt(sum(v * v for v in vec)) or 1.0
#     return [v / norm for v in vec]

# The embedding model is what converts human language into machine-readable vectors
def _embed(texts: list[str]) -> list[list[float]]:
    client = get_client()
    # if client is None:
        # return [_fallback_embed(t) for t in texts]
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    from aegis.observability.cost import log_llm_call

    log_llm_call("rag.embed", EMBED_MODEL, resp.usage)
    return [d.embedding for d in resp.data]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


@trace("rag.build")
def build_store(transactions: list[Transaction]) -> None:
    texts = [f"{t.date} {t.description} ${t.amount} [{t.category}]" for t in transactions]
    vectors = _embed(texts)
    records = [
        {"text": txt, "vector": vec, "meta": t.model_dump()}
        for txt, vec, t in zip(texts, vectors, transactions)
    ]
    _STORE_FILE.write_text(json.dumps(records))


@trace("rag.query")
def query(text: str, k: int = 5) -> list[dict]:
    if not _STORE_FILE.exists():
        return []
    records = json.loads(_STORE_FILE.read_text())
    qvec = _embed([text])[0]
    scored = sorted(records, key=lambda r: _cosine(qvec, r["vector"]), reverse=True)
    return scored[:k]
