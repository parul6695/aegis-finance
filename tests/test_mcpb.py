"""The Claude Desktop bundle (MCPB): valid manifest, lean deps, right contents."""
import json
import tomllib
import zipfile
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
MCPB = ROOT / "mcpb"


def _build(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_mcpb", ROOT / "scripts" / "build_mcpb.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build(tmp_path)


def test_manifest_matches_the_official_v0_4_schema():
    manifest = json.loads((MCPB / "manifest.json").read_text())
    jsonschema.validate(manifest, json.loads((MCPB / "manifest.schema.json").read_text()))
    assert manifest["server"]["type"] == "uv"


def test_settings_screen_offers_folder_picker_and_masked_key():
    cfg = json.loads((MCPB / "manifest.json").read_text())["user_config"]
    assert cfg["statements_folder"]["type"] == "directory"
    assert cfg["openai_api_key"]["sensitive"] is True and cfg["openai_api_key"]["required"] is False


def test_bundle_dependencies_are_a_lean_subset_of_the_package():
    full = {d.split(">")[0].split("<")[0].split("=")[0].split("[")[0].strip()
            for d in tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]}
    lean = {d.split(">")[0].split("<")[0].split("=")[0].strip()
            for d in tomllib.loads((MCPB / "pyproject.toml").read_text())["project"]["dependencies"]}
    assert lean == {"mcp", "openai", "python-dotenv", "pdfplumber", "opentelemetry-api"}
    assert lean <= full
    assert not lean & {"gradio", "chromadb", "pandas", "crewai"}


def test_built_bundle_has_the_server_sample_and_version_but_no_crew(tmp_path):
    bundle = _build(tmp_path)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert bundle.name == f"aegis-finance-{version}.mcpb"
    with zipfile.ZipFile(bundle) as z:
        names = set(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
    assert {"manifest.json", "pyproject.toml", "icon.png", "LICENSE", "src/server.py",
            "aegis/mcp/server.py", "aegis/sample_data/sample_card_statement.csv"} <= names
    assert not any(n.startswith("aegis/crew/") or "__pycache__" in n or n == "manifest.schema.json" for n in names)
    assert manifest["version"] == version
