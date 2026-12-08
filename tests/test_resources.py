"""Tests for offline MCP Resources and MCPServer registration."""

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
from tests.test_tool_schemas import OFFLINE_TOOLS, TOOL_INPUT_MODELS


def test_crs_reference_resource_valid_json_offline() -> None:
    raw = render_crs_reference_json()
    data = json.loads(raw)
    codes = {entry["code"] for entry in data["coordinate_reference_systems"]}
    assert "EPSG:3067" in codes
    assert "EPSG:4326" in codes
    assert "always_xy=True" in data["axis_order_convention"]


def test_sources_resource_includes_all_providers_and_cc_by_4() -> None:
    raw = render_sources_json()
    data = json.loads(raw)
    sources = {s["id"]: s for s in data["sources"]}
    assert {
        "nls_geocoding_v2",
        "nls_geographic_names_v1",
        "metsakeskus_forest_stands_wfs",
        "syke_protected_sites_wfs",
    } <= set(sources)
    for source in sources.values():
        assert source["license"], source["id"]
        assert source["license_url"].startswith("https://"), source["id"]
        assert source["attribution"], source["id"]

    # Every tool that calls an upstream API must name its source (and so its license).
    sourced_tools = {tool for s in sources.values() for tool in s["tools"]}
    assert set(TOOL_INPUT_MODELS) - OFFLINE_TOOLS <= sourced_tools


async def test_server_registers_all_tools_resources_and_prompts() -> None:
    server = create_server(Settings(nls_api_key=None))
    assert server.instructions is not None
    assert "EPSG:3067" in server.instructions
    assert server.http_options.stateless_http is True
    assert server.http_options.json_response is True

    tools = await server.list_tools()
    tools_by_name = {t.name: t for t in tools}
    assert set(tools_by_name.keys()) == set(TOOL_INPUT_MODELS)

    for name, tool in tools_by_name.items():
        assert tool.title, f"Tool {name} missing title"
        assert tool.annotations is not None, f"Tool {name} missing annotations"
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.idempotent_hint is True
        expected_open_world = name not in OFFLINE_TOOLS
        assert tool.annotations.open_world_hint is expected_open_world
        assert tool.output_schema is not None, f"Tool {name} missing structured outputSchema"

    resources = await server.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    assert CRS_REFERENCE_URI in resource_uris
    assert SOURCES_URI in resource_uris

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert "site_spatial_brief_fi" in prompt_names


async def test_resource_fallback_tools_return_resource_content() -> None:
    server = create_server(Settings(nls_api_key=None))
    for tool_name, render in (
        ("get_crs_reference_fi", render_crs_reference_json),
        ("get_data_sources_fi", render_sources_json),
    ):
        result = await server.call_tool(tool_name, {})
        assert result.is_error is not True
        content = dict(result.structured_content)
        content.pop("setup", None)  # the tool adds this connection's setup; the resource can't
        assert content == json.loads(render())

    sources = (await server.call_tool("get_data_sources_fi", {})).structured_content
    assert all(s["attribution"] for s in sources["sources"])
    cc_by = [s for s in sources["sources"] if s["license"].startswith("CC BY 4.0")]
    assert cc_by and all("CC BY 4.0" in s["attribution"] for s in cc_by)
