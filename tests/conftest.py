"""Test isolation: run fully offline and never touch the developer's real data.

These env vars must be set BEFORE `aegis.config` is imported (it reads them at import
time). python-dotenv never overrides variables that already exist, so blank values
here also stop a local .env from injecting real API keys or aggregator credentials.
"""
import os
import tempfile
from pathlib import Path

_TMP_HOME = Path(tempfile.mkdtemp(prefix="aegis-test-home-"))
os.environ.update(
    {
        "AEGIS_HOME": str(_TMP_HOME),
        "AEGIS_STATEMENTS_DIR": str(_TMP_HOME / "statements"),
        "AEGIS_OFFLINE": "1",
        "OPENAI_API_KEY": "",
        "AEGIS_LLM_BASE_URL": "",
        "AEGIS_USE_SKLEARN": "",
        "AEGIS_FT_MODEL": "",
        "SOPHTRON_USER_ID": "",
        "SOPHTRON_ACCESS_KEY": "",
        "PUSHOVER_USER": "",
        "PUSHOVER_TOKEN": "",
    }
)

import pytest  # noqa: E402

from aegis import analysis  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_cache():
    analysis.reset_cache()
    yield
    analysis.reset_cache()


@pytest.fixture
def statements_dir(tmp_path, monkeypatch):
    """A temporary statements folder wired into the analysis layer."""
    d = tmp_path / "statements"
    d.mkdir()
    monkeypatch.setattr(analysis, "STATEMENTS_DIR", d)
    return d


HEADER = "Trans. Date,Post Date,Description,Amount,Category\n"


def write_csv(path: Path, rows: list[str]) -> Path:
    path.write_text(HEADER + "\n".join(rows) + "\n")
    return path
