"""Tests for offline MCP Resources and FastMCP server registration."""

from __future__ import annotations

import json

from fi_geo_mcp.config import Settings
from fi_geo_mcp.resources import (
    CRS_REFERENCE_URI,
    SOURCES_URI,
    render_crs_reference_json,
    render_sources_json,
)
from fi_geo_mcp.server import create_server


def test_crs_reference_resource_valid_json_offline() -> None:
    raw = render_crs_reference_json()
    data = json.loads(raw)
    codes = {entry["code"] for entry in data["coordinate_reference_systems"]}
    assert "EPSG:3067" in codes
    assert "EPSG:4326" in codes
    assert "always_xy=True" in data["axis_order_convention"]


def test_sources_resource_includes_nls_and_cc_by_4() -> None:
    raw = render_sources_json()
    data = json.loads(raw)
    sources = {s["id"]: s for s in data["active_sources_v1"]}
    assert "nls_geocoding_v2" in sources
    assert "nls_geographic_names_v1" in sources
    assert sources["nls_geocoding_v2"]["license"] == "CC BY 4.0"
    assert sources["nls_geographic_names_v1"]["license"] == "CC BY 4.0"
    v2_sources = {s["id"]: s for s in data["active_sources_v2"]}
    assert "metsakeskus_forest_stands_wfs" in v2_sources
    assert "syke_protected_sites_wfs" in v2_sources
    assert v2_sources["metsakeskus_forest_stands_wfs"]["license"] == "CC BY 4.0"
    assert v2_sources["syke_protected_sites_wfs"]["license"] == "CC BY 4.0"


async def test_fastmcp_server_registers_all_v1_and_v2_tools_and_resources() -> None:
    server = create_server(Settings(nls_api_key=None))
    assert server.instructions is not None
    assert "EPSG:3067" in server.instructions
    assert server.settings.stateless_http is True

    tools = await server.list_tools()
    tools_by_name = {t.name: t for t in tools}
    assert set(tools_by_name.keys()) == {
        "transform_coordinates",
        "geocode_place_fi",
        "reverse_geocode_fi",
        "query_geographic_names_fi",
        "query_forest_stands_fi",
        "query_protected_areas_fi",
    }

    for name, tool in tools_by_name.items():
        assert tool.title, f"Tool {name} missing title"
        assert tool.annotations is not None, f"Tool {name} missing annotations"
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False
        assert tool.annotations.idempotentHint is True
        expected_open_world = name != "transform_coordinates"
        assert tool.annotations.openWorldHint is expected_open_world
        assert tool.outputSchema is not None, f"Tool {name} missing structured outputSchema"

    resources = await server.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    assert CRS_REFERENCE_URI in resource_uris
    assert SOURCES_URI in resource_uris

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert "site_spatial_brief_fi" in prompt_names
