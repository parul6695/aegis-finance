"""Option C: statements reach Aegis without anyone curating a folder (all local)."""
from pathlib import Path

import pytest
from conftest import write_csv

from aegis import analysis
from aegis.sources import discovery

SAMPLE_PDF = Path(__file__).resolve().parents[1] / "data" / "sample_card_statement.pdf"
ROW = "01/05/2026,01/06/2026,WHOLE FOODS MKT,100.00,Groceries"


@pytest.fixture
def downloads(tmp_path, monkeypatch):
    d = tmp_path / "Downloads"
    d.mkdir()
    monkeypatch.setattr(analysis, "IMPORT_DIRS", [d])
    discovery._verdicts.clear()
    return d


# --- detection: structural, never by file name -------------------------------------------

def test_bank_csv_is_recognized(tmp_path):
    f = write_csv(tmp_path / "export.csv", [ROW, "01/09/2026,01/10/2026,TRADER JOES,20.00,Groceries"])
    assert discovery.looks_like_statement(f)


def test_csv_with_statement_like_headers_but_no_amounts_is_rejected(tmp_path):
    f = tmp_path / "contacts.csv"
    f.write_text("Name,Date,Value\nAda,someday,high\nBob,never,low\n")
    assert not discovery.looks_like_statement(f)


def test_statement_named_file_that_is_not_one_is_rejected(tmp_path):
    f = tmp_path / "card_statement_jan.csv"
    f.write_text("hello,world\n1,2\n")
    assert not discovery.looks_like_statement(f)


def test_sample_pdf_statement_is_recognized_locally():
    assert discovery.looks_like_statement(SAMPLE_PDF)


def test_garbage_pdf_is_rejected(tmp_path):
    f = tmp_path / "statement.pdf"
    f.write_bytes(b"not really a pdf")
    assert not discovery.looks_like_statement(f)


# --- import: copy, never move; idempotent ---------------------------------------------------

def test_import_copies_once_and_leaves_the_source(tmp_path, downloads):
    src = write_csv(downloads / "export.csv", [ROW, ROW.replace("100.00", "5.00")])
    dest = tmp_path / "statements"
    first = discovery.import_statements([downloads], dest)
    again = discovery.import_statements([downloads], dest)
    assert [r["status"] for r in first] == ["imported"]
    assert [r["status"] for r in again] == ["already_imported"]
    assert src.exists() and len(list(dest.iterdir())) == 1


def test_preview_copies_nothing(tmp_path, downloads):
    write_csv(downloads / "export.csv", [ROW, ROW])
    dest = tmp_path / "statements"
    assert [r["status"] for r in discovery.import_statements([downloads], dest, dry_run=True)] == ["would_import"]
    assert not dest.exists()


# --- auto-import inside a running server ----------------------------------------------------

def test_new_download_is_picked_up_without_a_restart(statements_dir, downloads):
    assert analysis.spending_summary()["data_source"] == "sample"
    write_csv(downloads / "jan.csv", [ROW, ROW.replace("WHOLE FOODS MKT", "TRADER JOES")])
    analysis._LAST_IMPORT = analysis._NEVER  # skip the 30 s throttle for the test
    s = analysis.spending_summary()
    assert s["data_source"] == "statements" and s["total_spend"] == 200.0


def test_file_added_to_statements_folder_invalidates_the_cache(statements_dir):
    write_csv(statements_dir / "a.csv", [ROW])
    assert analysis.spending_summary()["total_spend"] == 100.0
    write_csv(statements_dir / "b.csv", ["02/01/2026,02/02/2026,SHELL OIL,40.00,Gas"])
    assert analysis.spending_summary()["total_spend"] == 140.0  # no reset_cache() needed


def test_nothing_outside_aegis_is_scanned_unless_opted_in(statements_dir, monkeypatch, tmp_path):
    monkeypatch.setattr(analysis, "IMPORT_DIRS", [])
    assert analysis.sync_imports(force=True) == []


def test_public_demo_never_imports(statements_dir, downloads, monkeypatch):
    write_csv(downloads / "jan.csv", [ROW, ROW])
    monkeypatch.setattr(analysis, "PUBLIC_DEMO", True)
    assert analysis.sync_imports(force=True) == []
    assert analysis.data_source() == "sample"


# --- drag-and-drop handler and CLI --------------------------------------------------------------

def test_upload_adds_statements_and_rejects_other_files(statements_dir, tmp_path, monkeypatch):
    from aegis import upload

    monkeypatch.setattr(upload, "STATEMENTS_DIR", statements_dir)
    good = write_csv(tmp_path / "jan.csv", [ROW, ROW])
    bad = tmp_path / "notes.csv"
    bad.write_text("a,b\n1,2\n")
    report = upload.add_statements([str(good), str(bad)])
    assert "**jan.csv**: added" in report and "**notes.csv**: not recognized" in report
    assert analysis.data_source() == "statements"


def test_upload_is_disabled_on_the_public_demo(monkeypatch, tmp_path):
    from aegis import upload

    monkeypatch.setattr(upload, "PUBLIC_DEMO", True)
    assert "turned off" in upload.add_statements([str(tmp_path / "x.csv")])


def test_cli_previews_by_default_and_imports_with_yes(tmp_path, downloads, monkeypatch, capsys):
    from aegis import config

    dest = tmp_path / "statements"
    monkeypatch.setattr(config, "STATEMENTS_DIR", dest)
    write_csv(downloads / "jan.csv", [ROW, ROW])
    discovery.main([str(downloads)])
    assert "would_import" in capsys.readouterr().out and not dest.exists()
    discovery.main([str(downloads), "--yes"])
    assert "imported" in capsys.readouterr().out and len(list(dest.iterdir())) == 1


def test_a_statement_is_seen_right_after_the_computer_starts(monkeypatch, tmp_path):
    """time.monotonic() starts near 0 at boot; that must not look like 'imported just now'."""
    looked = []
    monkeypatch.setattr(analysis, "IMPORT_DIRS", [tmp_path])
    monkeypatch.setattr(analysis.time, "monotonic", lambda: 5.0)
    monkeypatch.setattr("aegis.sources.discovery.import_statements", lambda *a: looked.append(1) or [])
    analysis.reset_cache()
    analysis.sync_imports()
    analysis.sync_imports()
    assert looked == [1]
