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
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "transform_coordinates",
        "geocode_place_fi",
        "reverse_geocode_fi",
        "query_geographic_names_fi",
        "query_forest_stands_fi",
        "query_protected_areas_fi",
    }

    resources = await server.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    assert CRS_REFERENCE_URI in resource_uris
    assert SOURCES_URI in resource_uris
