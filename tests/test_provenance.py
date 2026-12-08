"""Provenance: upstream requests are recorded per tool call and attached to networked results."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx
import respx

from fi_geo_mcp import __version__
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.clients.syke import SYKE_PROTECTED_SITES_LAYERS, SykeClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.provenance import OPERATION_SOURCES, record_request, start_log
from fi_geo_mcp.resources import render_sources_json
from fi_geo_mcp.schemas.common import NetworkOutput
from fi_geo_mcp.server import _with_provenance, create_server
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi
from tests.conftest import TEST_API_KEY
from tests.test_tool_schemas import OFFLINE_TOOLS
from tests.test_tools_geocoding import JOENSUU_FEATURE, SEARCH_URL

WFS_EMPTY = {"type": "FeatureCollection", "numberMatched": 0, "features": []}


async def test_networked_result_carries_requests_and_sources(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = SykeClient(settings=Settings(nls_api_key=None), http_client=http_client)
    respx_mock.get(url__startswith="https://").mock(
        return_value=httpx.Response(200, json=WFS_EMPTY)
    )

    async def tool() -> Any:
        return await handle_query_protected_areas_fi(
            {"around": {"x": 641000, "y": 7001000, "crs": "EPSG:3067"}}, client=client
        )

    result = await _with_provenance(tool)(response_format="detailed")

    assert isinstance(result, NetworkOutput)
    prov = result.provenance
    assert prov is not None
    assert prov.server_version == __version__
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", prov.retrieved_at)
    assert prov.sources == ["syke_protected_sites_wfs"]
    assert prov.request_count == len(SYKE_PROTECTED_SITES_LAYERS)
    assert len(prov.requests) == len(SYKE_PROTECTED_SITES_LAYERS)
    for req in prov.requests:
        assert req.method == "GET" and req.status == 200
        assert req.url.startswith("https://") and "bbox=" in req.url


async def test_nls_key_never_appears_in_provenance(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [JOENSUU_FEATURE]}
        )
    )

    async def tool() -> Any:
        return await handle_geocode_place_fi({"query": "Joensuu"}, client=nls_client)

    result = await _with_provenance(tool)(response_format="detailed")

    dumped = result.model_dump_json()
    assert result.provenance.sources == ["nls_geocoding_v2"]
    assert TEST_API_KEY not in dumped
    assert "Authorization" not in dumped


async def test_identical_requests_are_counted_once_and_log_is_per_call() -> None:
    log, _ = start_log()
    for _ in range(3):
        record_request(operation="luke_mvmi_tile", method="GET", url="https://x/t.tif", status=206)
    record_request(operation="luke_mvmi_header", method="GET", url="https://x/t.tif", status=206)
    assert [(e.operation, e.count) for e in log] == [("luke_mvmi_tile", 3), ("luke_mvmi_header", 1)]


async def test_concurrent_calls_keep_separate_logs() -> None:
    async def tool(op: str) -> Any:
        async def inner() -> NetworkOutput:
            await asyncio.sleep(0)
            await asyncio.gather(
                asyncio.to_thread(
                    record_request, operation=op, method="GET", url=f"https://{op}", status=200
                )
            )
            return NetworkOutput()

        return await _with_provenance(inner)(response_format="detailed")

    a, b = await asyncio.gather(tool("gtk_soil"), tool("syke_groundwater"))
    assert [r.operation for r in a.provenance.requests] == ["gtk_soil"]
    assert [r.operation for r in b.provenance.requests] == ["syke_groundwater"]


def test_record_outside_a_tool_call_is_ignored() -> None:
    record_request(operation="gtk_soil", method="GET", url="https://x", status=200)


def test_every_operation_maps_to_a_catalogue_source() -> None:
    import json

    ids = {s["id"] for s in json.loads(render_sources_json())["sources"]}
    assert set(OPERATION_SOURCES.values()) <= ids


async def test_published_output_schemas_expose_provenance_on_networked_tools_only() -> None:
    server = create_server(Settings(nls_api_key=None))
    tools = await server.list_tools()
    for tool in tools:
        props = (tool.output_schema or {}).get("properties", {})
        if tool.name in OFFLINE_TOOLS:
            assert "provenance" not in props, tool.name
        else:
            assert "provenance" in props, tool.name


async def test_concise_is_default_and_omits_request_list() -> None:
    async def inner() -> NetworkOutput:
        for _ in range(2):
            record_request(operation="gtk_soil", method="GET", url="https://x", status=200)
        return NetworkOutput()

    prov = (await _with_provenance(inner)()).provenance
    assert prov.requests is None
    assert prov.request_count == 2
    assert prov.sources == ["gtk_maapera_wfs"]


async def test_response_format_is_published_on_networked_tools_only() -> None:
    server = create_server(Settings(nls_api_key=None))
    for tool in await server.list_tools():
        props = tool.input_schema["properties"]
        if tool.name in OFFLINE_TOOLS:
            assert "response_format" not in props, tool.name
        else:
            assert props["response_format"]["enum"] == ["concise", "detailed"], tool.name
            assert props["response_format"]["default"] == "concise"
