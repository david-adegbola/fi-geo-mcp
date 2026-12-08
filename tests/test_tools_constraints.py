"""Mocked tests for get_site_constraints_fi (combined constraint screening)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.museovirasto import MuseovirastoClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.constraints import GetSiteConstraintsOutput
from fi_geo_mcp.tools.constraints import handle_get_site_constraints_fi

SYKE = "https://paikkatiedot.ymparisto.fi/geoserver/"
METSAKESKUS = "https://avoin.metsakeskus.fi/"
MUSEOVIRASTO = "https://geoserver.museovirasto.fi/"
BBOX = {"min_x": 430000, "min_y": 6900000, "max_x": 431000, "max_y": 6901000, "crs": "EPSG:3067"}
EMPTY = {"type": "FeatureCollection", "features": []}


def _fc(*props: dict) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": None, "properties": p} for p in props],
    }


def _syke(request: httpx.Request) -> httpx.Response:
    layer = request.url.params["typeNames"]
    if layer == "inspire_ps:PS.ProtectedSitesSpecialAreaOfConservation":
        return httpx.Response(200, json=_fc({"naturaCode": "FI0900001", "name": "Natura X"}))
    if layer == "inspire_hy:HY.Network.WatercourseLink":
        return httpx.Response(200, json=_fc({"uomanro": 1006012601125, "pituus_m": 2523.03}))
    if layer.endswith("Vesistotulva_1_100a") and "BETWEEN" in request.url.params["CQL_FILTER"]:
        return httpx.Response(200, json=_fc({"syvsuojluokka": "0 - 0.5 m"}))
    return httpx.Response(200, json=EMPTY)


def _clients(http_client: httpx.AsyncClient) -> dict:
    cfg = Settings()
    return {
        "syke": SykeClient(settings=cfg, http_client=http_client),
        "metsakeskus": MetsakeskusClient(settings=cfg, http_client=http_client),
        "museovirasto": MuseovirastoClient(settings=cfg, http_client=http_client),
    }


async def test_constraints_combines_layers_and_isolates_failures(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    syke = respx_mock.get(url__startswith=SYKE).mock(side_effect=_syke)
    respx_mock.get(url__startswith=METSAKESKUS).mock(return_value=httpx.Response(503))
    respx_mock.get(url__startswith=MUSEOVIRASTO).mock(return_value=httpx.Response(200, json=EMPTY))

    result = await handle_get_site_constraints_fi(
        {"bbox": BBOX, "buffer_m": 200, "limit": 3}, **_clients(http_client)
    )

    assert isinstance(result, GetSiteConstraintsOutput)
    assert result.searched_bbox_tm35fin == [429800.0, 6899800.0, 431200.0, 6901200.0]
    bbox_params = [c.request.url.params.get("bbox", "") for c in syke.calls]
    assert any(p.startswith("429800.000,6899800.000,431200.000,6901200.000") for p in bbox_params)
    flags = result.flags
    assert flags.protected_area is True
    assert flags.key_habitat is None
    assert flags.heritage_site is False
    assert flags.groundwater_area is False
    assert flags.flood_zone_1_100a is True
    assert flags.watercourse is True
    assert result.protected_areas[0].name == "Natura X"
    assert result.watercourses[0].watercourse_id == "1006012601125"
    assert len(result.warnings) == 1 and result.warnings[0].startswith("key_habitats: ")
    assert len(result.attributions) == 3


async def test_constraints_all_layers_failing_returns_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    for host in (SYKE, METSAKESKUS, MUSEOVIRASTO):
        respx_mock.get(url__startswith=host).mock(return_value=httpx.Response(502))
    result = await handle_get_site_constraints_fi({"bbox": BBOX}, **_clients(http_client))
    assert isinstance(result, ToolErrorResponse)
    assert result.error.startswith("UPSTREAM_")


async def test_constraints_rejects_oversized_buffer(http_client: httpx.AsyncClient) -> None:
    result = await handle_get_site_constraints_fi(
        {"bbox": BBOX, "buffer_m": 5000}, **_clients(http_client)
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


async def test_constraints_without_flood_map_and_nothing_found_is_not_mapped(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    for host in (SYKE, METSAKESKUS, MUSEOVIRASTO):
        respx_mock.get(url__startswith=host).mock(return_value=httpx.Response(200, json=EMPTY))
    result = await handle_get_site_constraints_fi({"bbox": BBOX}, **_clients(http_client))
    assert isinstance(result, GetSiteConstraintsOutput)
    assert result.flags.flood_zone_1_100a is None
    assert result.result_status == "not_mapped"
    assert any("flood exposure here is unknown" in note for note in result.limitations)
