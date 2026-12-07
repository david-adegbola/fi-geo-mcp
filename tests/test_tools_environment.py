"""Mocked tests for query_protected_areas_fi (SYKE INSPIRE Protected Sites WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.syke import (
    SYKE_PROTECTED_SITES_LAYERS,
    SYKE_PROTECTED_SITES_WFS_PATH,
    SykeClient,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.environment import QueryProtectedAreasOutput
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi

WFS_URL = f"https://paikkatiedot.ymparisto.fi{SYKE_PROTECTED_SITES_WFS_PATH}"

NATURA_FEATURE = {
    "type": "Feature",
    "id": "PS.ProtectedSitesSpecialAreaOfConservation.794",
    "geometry": {
        "type": "MultiPolygon",
        "coordinates": [
            [
                [
                    [640000.0, 7000000.0],
                    [642000.0, 7000000.0],
                    [642000.0, 7002000.0],
                    [640000.0, 7002000.0],
                    [640000.0, 7000000.0],
                ]
            ]
        ],
    },
    "properties": {
        "naturatunnus": "FI0700010",
        "nimisuomi": "Kolin kansallispuisto",
        "aluetyyppi": "SAC",
        "paatospala_ha": 3000.5,
    },
}


async def test_query_protected_areas_tm35fin_bbox_happy_path(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = SykeClient(settings=Settings(nls_api_key=None), http_client=http_client)
    routes = []
    for layer in SYKE_PROTECTED_SITES_LAYERS:
        features = (
            [NATURA_FEATURE]
            if layer in (SYKE_PROTECTED_SITES_LAYERS[0], SYKE_PROTECTED_SITES_LAYERS[4])
            else []
        )
        routes.append(
            respx_mock.get(url__startswith=WFS_URL, params={"typeNames": layer}).mock(
                return_value=httpx.Response(
                    200,
                    json={
                        "type": "FeatureCollection",
                        "numberMatched": len(features),
                        "features": features,
                    },
                )
            )
        )

    result = await handle_query_protected_areas_fi(
        {
            "bbox": {
                "min_x": 635000.0,
                "min_y": 6995000.0,
                "max_x": 645000.0,
                "max_y": 7005000.0,
                "crs": "EPSG:3067",
            },
            "limit": 1,
        },
        client=client,
    )

    assert all(route.called for route in routes)
    for route in routes:
        params = route.calls.last.request.url.params
        assert params["service"] == "WFS"
        assert params["outputFormat"] == "application/json"
        assert params["srsName"] == "EPSG:3067"

    assert isinstance(result, QueryProtectedAreasOutput)
    assert result.count == 1
    assert result.truncated is True
    area = result.areas[0]
    assert area.site_id == "FI0700010"
    assert area.name == "Kolin kansallispuisto"
    assert area.designation == "SAC"
    assert area.area_ha == 3000.5
    assert area.centroid is not None
    assert "CC BY 4.0" in result.attribution


async def test_query_protected_areas_upstream_timeout(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = SykeClient(settings=Settings(nls_api_key=None), http_client=http_client)
    respx_mock.get(url__startswith=WFS_URL).mock(side_effect=httpx.ReadTimeout("timeout"))

    result = await handle_query_protected_areas_fi(
        {
            "bbox": {
                "min_x": 24.8,
                "min_y": 60.1,
                "max_x": 25.1,
                "max_y": 60.3,
                "crs": "EPSG:4326",
            }
        },
        client=client,
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "UPSTREAM_TIMEOUT"
