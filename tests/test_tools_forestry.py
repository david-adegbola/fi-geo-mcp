"""Mocked tests for query_forest_stands_fi (Metsakeskus WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.metsakeskus import METSAKESKUS_STAND_WFS_PATH, MetsakeskusClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.forestry import QueryForestStandsOutput
from fi_geo_mcp.tools.forestry import handle_query_forest_stands_fi

WFS_URL = f"https://avoin.metsakeskus.fi{METSAKESKUS_STAND_WFS_PATH}"

STAND_FEATURE = {
    "type": "Feature",
    "id": "stand.98765",
    "geometry": {
        "type": "Polygon",
        "coordinates": [
            [
                [641000.0, 6944000.0],
                [641200.0, 6944000.0],
                [641200.0, 6944200.0],
                [641000.0, 6944200.0],
                [641000.0, 6944000.0],
            ]
        ],
    },
    "properties": {
        "STANDNUMBER": 98765,
        "AREA": 3.45,
        "MAINTREESPECIES": 1,
        "FERTILITYCLASS": 3,
        "DEVELOPMENTCLASS": "03",
        "MEANAGE": 55,
        "MEANHEIGHT": 18.4,
        "VOLUME": 215.6,
    },
}


async def test_query_forest_stands_wgs84_bbox_converts_to_tm35fin(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = MetsakeskusClient(settings=Settings(nls_api_key=None), http_client=http_client)
    route = respx_mock.get(url__startswith=WFS_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "numberMatched": 15,
                "features": [STAND_FEATURE],
            },
        )
    )

    result = await handle_query_forest_stands_fi(
        {
            "bbox": {
                "min_x": 29.7,
                "min_y": 62.58,
                "max_x": 29.8,
                "max_y": 62.62,
                "crs": "EPSG:4326",
            },
            "limit": 5,
        },
        client=client,
    )

    assert route.called
    params = route.calls.last.request.url.params
    assert params["service"] == "WFS"
    assert params["outputFormat"] == "application/json"
    assert params["srsName"] == "EPSG:3067"
    assert params["count"] == "5"
    assert params["bbox"].endswith(",EPSG:3067")

    assert isinstance(result, QueryForestStandsOutput)
    assert result.count == 1
    assert result.truncated is True
    stand = result.stands[0]
    assert stand.stand_id == "stand.98765"
    assert stand.area_ha == 3.45
    assert stand.main_tree_species == "1"
    assert stand.fertility_class == "3"
    assert stand.development_class == "03"
    assert stand.mean_age_years == 55
    assert stand.mean_height_m == 18.4
    assert stand.volume_m3_per_ha == 215.6
    assert stand.centroid is not None
    assert 29.0 < stand.centroid.wgs84.lon < 30.5
    assert "CC BY 4.0" in result.attribution


async def test_query_forest_stands_rejects_out_of_finland_bbox(
    http_client: httpx.AsyncClient,
) -> None:
    client = MetsakeskusClient(settings=Settings(nls_api_key=None), http_client=http_client)
    result = await handle_query_forest_stands_fi(
        {
            "bbox": {
                "min_x": -1.0,
                "min_y": 51.0,
                "max_x": 0.0,
                "max_y": 52.0,
                "crs": "EPSG:4326",
            }
        },
        client=client,
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "OUT_OF_FINLAND_BOUNDS"
