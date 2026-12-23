"""Build the Claude Desktop bundle (MCPB): one file users double-click to install Aegis.

    uv run --no-config python scripts/build_mcpb.py
    # -> dist/aegis-finance-<version>.mcpb

Assembles mcpb/ (manifest, lean pyproject, launcher, icon) plus the `aegis` package (without
the CrewAI demo), stamps the package version into the manifest and bundle pyproject,
validates the manifest against the official MCPB v0.4 schema (mcpb/manifest.schema.json),
and zips it. An MCPB file is a ZIP with manifest.json at its root.

Format reference: github.com/modelcontextprotocol/mcpb (MANIFEST.md, examples/hello-world-uv).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "mcpb"
SKIP_DIRS = {"__pycache__", ".venv", "crew"}          # crew: the CrewAI demo is not shipped
SKIP_FILES = {"manifest.schema.json", ".DS_Store"}


def package_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def validate(manifest: dict) -> None:
    import jsonschema  # installed with mcp

    schema = json.loads((SRC / "manifest.schema.json").read_text())
    jsonschema.validate(manifest, schema)


def _copy_tree(src: Path, dst: Path) -> None:
    for p in src.rglob("*"):
        rel = p.relative_to(src)
        if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES or p.suffix == ".pyc":
            continue
        target = dst / rel
        if p.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)


def build(out_dir: Path | None = None) -> Path:
    version = package_version()
    out_dir = out_dir or ROOT / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "bundle"
        _copy_tree(SRC, stage)
        _copy_tree(ROOT / "aegis", stage / "aegis")
        shutil.copy2(ROOT / "LICENSE", stage / "LICENSE")

        manifest_path = stage / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["version"] = version
        validate(manifest)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

        pyproject = stage / "pyproject.toml"
        pyproject.write_text(re.sub(r'(?m)^version = ".*"$', f'version = "{version}"', pyproject.read_text(), count=1))

        bundle = out_dir / f"aegis-finance-{version}.mcpb"
        bundle.unlink(missing_ok=True)
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(stage.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(stage).as_posix())
    return bundle


if __name__ == "__main__":
    path = build(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
    print(f"Built {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path} "
          f"({path.stat().st_size // 1024} KB, {len(names)} files)")
