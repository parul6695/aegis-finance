"""What a new user's machine does: empty key, blocked folder, odd files, several tools at once."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from aegis import analysis
from aegis.ingestion import categorizer
from aegis.models import Transaction

CSV = "Date,Description,Amount\n07/01/2026,CORNER SHOP,12.50\n07/02/2026,NETFLIX.COM,15.49\n"


@pytest.fixture
def downloads(tmp_path, monkeypatch):
    d = tmp_path / "Downloads"
    d.mkdir()
    monkeypatch.setattr(analysis, "IMPORT_DIRS", [d])
    monkeypatch.setattr(analysis, "STATEMENTS_DIR", tmp_path / "statements")
    analysis.reset_cache()
    yield d
    d.chmod(0o755)
    monkeypatch.undo()
    analysis.reset_cache()


def test_unfilled_host_placeholder_is_not_an_api_key():
    env = {**os.environ, "OPENAI_API_KEY": "${user_config.openai_api_key}", "AEGIS_OFFLINE": ""}
    out = subprocess.run([sys.executable, "-c", "from aegis import config; print(config.has_openai())"],
                         env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


def test_a_failing_llm_leaves_categories_as_other_and_is_not_remembered(monkeypatch, tmp_path):
    monkeypatch.setattr(categorizer, "_CACHE_FILE", tmp_path / "cache.json")
    monkeypatch.setattr(categorizer, "get_client", lambda: object())

    def boom(*a, **k):
        raise RuntimeError("401 bad key")

    monkeypatch.setattr(categorizer, "_llm_category", boom)
    t = categorizer.categorize([Transaction(date="2026-07-01", description="ZZ UNKNOWN", amount=1.0)])
    assert t[0].category == "Other" and "ZZ UNKNOWN" not in (tmp_path / "cache.json").read_text()


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs POSIX permissions")
def test_blocked_downloads_still_answers_and_says_how_to_fix_it(downloads):
    downloads.chmod(0)
    s = analysis.spending_summary()
    assert s["data_source"] == "sample" and s["total_spend"] > 0
    assert "Files and Folders" in s["data_warning"]


def test_one_unreadable_statement_does_not_hide_the_others(downloads):
    (downloads / "good.csv").write_text(CSV)
    analysis.spending_summary()
    (analysis.STATEMENTS_DIR / "broken.pdf").write_bytes(b"not a pdf")
    analysis.reset_cache()
    s = analysis.spending_summary()
    assert s["total_spend"] == 27.99 and "broken.pdf" in s["data_warning"]


def test_windows_encoded_statement_is_read(downloads):
    (downloads / "s.csv").write_bytes(CSV.replace("CORNER SHOP", "CAF\xc9 ROMA").encode("cp1252"))
    assert "CAF\xc9 ROMA" in [t.description for t in analysis.get_transactions()]


def test_parallel_first_calls_all_see_the_new_statement(downloads):
    (downloads / "s.csv").write_text(CSV)
    calls = [analysis.spending_summary, analysis.scan_leaks] * 6
    with ThreadPoolExecutor(12) as pool:
        assert {r["data_source"] for r in pool.map(lambda f: f(), calls)} == {"statements"}


def test_a_statement_arriving_mid_request_never_relabels_sample_numbers(downloads):
    with analysis.snapshot():
        before = analysis.spending_summary()
        (downloads / "s.csv").write_text(CSV)
        analysis._LAST_IMPORT = analysis._NEVER
        assert analysis.data_source() == before["data_source"] == "sample"
    assert analysis.data_source() == "statements"


def test_statement_dates_without_a_year_are_not_called_out_of_date(monkeypatch):
    monkeypatch.setattr(analysis, "data_source", lambda: "statements")
    txns = [Transaction(date="07/18", description="SHOP", amount=5.0)]
    assert analysis.freshness(txns, 90)["data_warning"] is None
    assert "no transactions" in analysis.freshness([], 90)["data_warning"]
