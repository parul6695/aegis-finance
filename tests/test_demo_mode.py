"""Demo switch: AEGIS_DEMO_SAMPLE forces the sample; the search index can't leak live data."""
from conftest import write_csv

from aegis import analysis, config
from aegis.models import Transaction
from aegis.rag import chroma_store


def test_demo_switch_ignores_credentials_statements_and_imports(statements_dir, monkeypatch, tmp_path):
    write_csv(statements_dir / "real.csv", ["01/05/2026,01/06/2026,WHOLE FOODS,10.00,Groceries"] * 2)
    monkeypatch.setattr(config, "SOPHTRON_USER_ID", "u")
    monkeypatch.setattr(config, "SOPHTRON_ACCESS_KEY", "k")
    monkeypatch.setattr(analysis, "IMPORT_DIRS", [tmp_path])
    monkeypatch.setattr(config, "DEMO_SAMPLE", True)
    monkeypatch.setattr(analysis, "DEMO_SAMPLE", True)
    assert config.has_sophtron() is False
    assert analysis.statement_files() == []          # real file names never surface
    assert analysis.sync_imports(force=True) == []
    assert analysis.data_source() == "sample"
    assert analysis.spending_summary()["data_source"] == "sample"


def _fake_index(monkeypatch, tmp_path):
    monkeypatch.setattr(chroma_store, "_CHROMA_DIR", tmp_path / "chroma")
    monkeypatch.setattr(chroma_store, "_embed", lambda texts: [[1.0, float(i % 3), 0.5] for i, _ in enumerate(texts)])


def _tx(desc):
    return Transaction(date="2026-12-01", description=desc, amount=5.0, category="Dining")


def test_index_is_per_source_and_rebuilds_when_data_changes(monkeypatch, tmp_path):
    _fake_index(monkeypatch, tmp_path)
    live = [_tx("REAL MERCHANT A"), _tx("REAL MERCHANT B")]
    assert chroma_store.ensure(live, "aggregator") == 2
    assert chroma_store.ensure(live, "aggregator") == -1           # unchanged: reused
    assert chroma_store.ensure(live + [_tx("NEW")], "aggregator") == 3  # new data: rebuilt
    assert chroma_store.ensure([_tx("SAMPLE ONLY")], "sample") == 1
    sample_hits = chroma_store.query("merchant", k=5, source="sample")
    assert [h["meta"]["description"] for h in sample_hits] == ["SAMPLE ONLY"]  # no live rows


def test_legacy_shared_index_is_removed(monkeypatch, tmp_path):
    _fake_index(monkeypatch, tmp_path)
    legacy = chroma_store._client().create_collection(chroma_store._COLLECTION)
    legacy.add(ids=["1"], embeddings=[[1.0, 0.0, 0.5]], documents=["REAL OLD ROW"], metadatas=[{"x": 1}])
    chroma_store.ensure([_tx("SAMPLE ONLY")], "sample")
    names = {c.name for c in chroma_store._client().list_collections()}
    assert chroma_store._COLLECTION not in names
