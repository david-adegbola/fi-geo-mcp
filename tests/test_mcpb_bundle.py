"""Consistency tests for the MCP Bundle (mcpb/) used for one-click Claude Desktop installs."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from fi_geo_mcp import __version__
from fi_geo_mcp.config import Settings

BUNDLE = Path(__file__).resolve().parent.parent / "mcpb"


def test_bundle_versions_match_package() -> None:
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    project = tomllib.loads((BUNDLE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert manifest["version"] == __version__
    assert project["version"] == __version__
    assert f"fi-geo-mcp=={__version__}" in project["dependencies"]


def test_bundle_uses_uv_runtime_and_optional_masked_key() -> None:
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    server = manifest["server"]
    assert manifest["manifest_version"] == "0.4"
    assert server["type"] == "uv"
    assert (BUNDLE / server["entry_point"]).exists()
    assert (BUNDLE / manifest["icon"]).exists()
    assert server["mcp_config"]["env"]["NLS_API_KEY"] == "${user_config.nls_api_key}"
    key = manifest["user_config"]["nls_api_key"]
    assert key["sensitive"] is True
    assert key["required"] is False


@pytest.mark.parametrize("value", ["", "   ", "${user_config.nls_api_key}"])
def test_unset_or_unsubstituted_key_is_treated_as_missing(value: str) -> None:
    assert Settings(nls_api_key=value).get_nls_api_key_value() is None


def test_real_key_is_kept() -> None:
    assert Settings(nls_api_key=" abc123 ").get_nls_api_key_value() == "abc123"


def test_citation_file_matches_package_version() -> None:
    cff = (Path(__file__).resolve().parents[1] / "CITATION.cff").read_text(encoding="utf-8")
    assert f"\nversion: {__version__}\n" in cff
    assert "date-released:" in cff and "repository-code:" in cff


def test_registry_server_json_matches_package_and_markers() -> None:
    root = Path(__file__).resolve().parents[1]
    server = json.loads((root / "server.json").read_text(encoding="utf-8"))
    name = server["name"]
    assert name == "io.github.david-adegbola/fi-geo-mcp"
    assert len(server["description"]) <= 100
    assert server["version"] == __version__
    pypi, oci = server["packages"]
    assert (pypi["registryType"], pypi["identifier"], pypi["version"]) == (
        "pypi",
        "fi-geo-mcp",
        __version__,
    )
    assert oci["identifier"] == f"ghcr.io/david-adegbola/fi-geo-mcp:{__version__}"
    # Ownership markers the registry checks on PyPI (README) and GHCR (image label).
    assert f"<!-- mcp-name: {name} -->" in (root / "README.md").read_text(encoding="utf-8")
    assert f'LABEL io.modelcontextprotocol.server.name="{name}"' in (root / "Dockerfile").read_text(
        encoding="utf-8"
    )
