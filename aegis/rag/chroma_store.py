"""Chroma-backed vector store (Phase 3 upgrade of the Phase-1 JSON store).

Same `build_store` / `query` interface as `aegis.rag.store`, but persisted in a real
vector DB (Chroma, cosine space) with OpenAI embeddings — so the chat can do semantic
retrieval over transactions ("what did I spend on coffee?"). Embeddings are computed
with our EMBED_MODEL (reusing cost logging) and handed to Chroma directly, so no
onnx/default-model download is needed.
"""
from __future__ import annotations

import chromadb

from aegis.config import ARTIFACTS_DIR, EMBED_MODEL, get_client
from aegis.models import Transaction
from aegis.observability.tracing import trace

_CHROMA_DIR = ARTIFACTS_DIR / "chroma"
_COLLECTION = "transactions"  # legacy single index (pre-0.3.0); deleted on first ensure()


def _name(source: str) -> str:
    """One index per data source, so a sample demo can never search live transactions."""
    return f"{_COLLECTION}-{source}"


def _signature(transactions: list[Transaction]) -> str:
    import hashlib

    h = hashlib.sha256()
    for t in transactions:
        h.update(f"{t.date}|{t.description}|{t.amount}|{t.category}\n".encode())
    return h.hexdigest()[:16]


def _embed(texts: list[str]) -> list[list[float]]:
    client = get_client()
    if client is None:
        raise RuntimeError("OpenAI client required for embeddings (set OPENAI_API_KEY).")
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    from aegis.observability.cost import log_llm_call

    log_llm_call("rag.embed", EMBED_MODEL, resp.usage)
    return [d.embedding for d in resp.data]


def _client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(_CHROMA_DIR))


def _text(t: Transaction) -> str:
    return f"{t.date} {t.description} ${t.amount:.2f} [{t.category}]"


def _meta(t: Transaction) -> dict:
    # Chroma metadata values must be str/int/float/bool (no None).
    return {
        "date": t.date or "",
        "description": t.description or "",
        "amount": float(t.amount),
        "category": t.category or "Other",
    }


@trace("rag.chroma.ensure")
def ensure(transactions: list[Transaction], source: str) -> int:
    """Make sure the index for `source` matches `transactions`; rebuild it if not.

    Returns -1 when the existing index was already current, else the number indexed.
    The legacy shared index (which could hold live data) is removed.
    """
    client = _client()
    try:
        client.delete_collection(_COLLECTION)
    except Exception:
        pass
    sig = _signature(transactions)
    try:
        coll = client.get_collection(_name(source))
        if (coll.metadata or {}).get("sig") == sig and coll.count() == len(transactions):
            return -1
    except Exception:
        pass
    return build_store(transactions, source, sig)


@trace("rag.chroma.build")
def build_store(transactions: list[Transaction], source: str = "sample", sig: str | None = None) -> int:
    client = _client()
    try:
        client.delete_collection(_name(source))
    except Exception:
        pass
    coll = client.create_collection(_name(source), metadata={"hnsw:space": "cosine",
                                                              "sig": sig or _signature(transactions)})
    if not transactions:
        return 0
    texts = [_text(t) for t in transactions]
    coll.add(
        ids=[str(i) for i in range(len(transactions))],
        embeddings=_embed(texts),
        documents=texts,
        metadatas=[_meta(t) for t in transactions],
    )
    return len(transactions)


@trace("rag.chroma.query")
def query(text: str, k: int = 5, source: str = "sample") -> list[dict]:
    client = _client()
    try:
        coll = client.get_collection(_name(source))
    except Exception:
        return []
    res = coll.query(query_embeddings=_embed([text]), n_results=k)
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]
    return [{"text": d, "meta": m, "distance": dist} for d, m, dist in zip(docs, metas, dists)]


def is_built(source: str = "sample") -> bool:
    try:
        return _client().get_collection(_name(source)).count() > 0
    except Exception:
        return False
