"""Mocked tests for query_forest_stands_fi (Metsakeskus WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.metsakeskus import METSAKESKUS_STAND_WFS_PATH, MetsakeskusClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.forestry import (
    QueryForestStandsOutput,
    QueryHarvestNoticesOutput,
    QueryKeyHabitatsOutput,
)
from fi_geo_mcp.tools.forestry import (
    handle_query_forest_stands_fi,
    handle_query_harvest_notices_fi,
    handle_query_key_habitats_fi,
)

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
    assert params["count"] == "6"  # limit + 1 detects truncation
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


NOTICE_WFS_URL = "https://avoin.metsakeskus.fi/rajapinnat/v1/forestusedeclaration/ows"
NOTICE_FEATURE = {
    "type": "Feature",
    "id": "forestusedeclaration.1",
    "geometry": STAND_FEATURE["geometry"],
    "properties": {
        "FORESTUSEDECLARATIONNUMBER": "1-2026-54731",
        "VALID_NOW": 1,
        "STANDNUMBER": 8,
        "STANDNUMBEREXTENSION": 0,
        "AREA": 0.4,
        "CUTTINGPURPOSE": 4,
        "CUTTINGREALIZATIONPRACTICE": 14,
        "DECLARATIONARRIVALDATE": "2026-11-24T14:49:36+02:00",
    },
}


async def test_query_harvest_notices_current_only_uses_cql_and_sorts_newest_first(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = MetsakeskusClient(settings=Settings(nls_api_key=None), http_client=http_client)
    route = respx_mock.get(url__startswith=NOTICE_WFS_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [NOTICE_FEATURE] * 3}
        )
    )

    result = await handle_query_harvest_notices_fi(
        {
            "bbox": {
                "min_x": 640000,
                "min_y": 6935000,
                "max_x": 650000,
                "max_y": 6945000,
                "crs": "EPSG:3067",
            },
            "limit": 2,
        },
        client=client,
    )

    params = route.calls.last.request.url.params
    assert params["typeNames"] == "v1:forestusedeclaration"
    assert params["sortBy"] == "DECLARATIONARRIVALDATE DESC"
    assert params["count"] == "3"
    assert "bbox" not in params
    assert params["CQL_FILTER"].startswith("(VALID_NOW=1) AND BBOX(GEOMETRY,640000.000,")

    assert isinstance(result, QueryHarvestNoticesOutput)
    assert result.count == 2
    assert result.truncated is True
    notice = result.notices[0]
    assert notice.notice_id == "1-2026-54731"
    assert notice.arrival_date == "2026-11-24"
    assert notice.in_force is True
    assert notice.area_ha == 0.4
    assert notice.cutting_method_code == "14"
    assert notice.stand_number == "8"
    assert notice.centroid is not None
    assert "CC BY 4.0" in result.attribution


async def test_query_harvest_notices_history_uses_plain_bbox(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = MetsakeskusClient(settings=Settings(nls_api_key=None), http_client=http_client)
    route = respx_mock.get(url__startswith=NOTICE_WFS_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )
    result = await handle_query_harvest_notices_fi(
        {
            "bbox": {"min_x": 29.7, "min_y": 62.58, "max_x": 29.8, "max_y": 62.62},
            "current_only": False,
        },
        client=client,
    )
    params = route.calls.last.request.url.params
    assert "CQL_FILTER" not in params
    assert params["bbox"].endswith(",EPSG:3067")
    assert isinstance(result, QueryHarvestNoticesOutput)
    assert result.count == 0
    assert result.truncated is False


HABITAT_WFS_URL = "https://avoin.metsakeskus.fi/rajapinnat/v1/habitat/ows"


async def test_query_key_habitats_parses_codes_and_dates(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = MetsakeskusClient(settings=Settings(nls_api_key=None), http_client=http_client)
    feature = {
        "type": "Feature",
        "id": "habitat.42",
        "geometry": STAND_FEATURE["geometry"],
        "properties": {
            "SPECIALFEATURECODE": 614,
            "SPECIALFEATUREADDITIONALCODE": 43,
            "CUTTINGRESTRICTION": 9,
            "AREA": 0.303,
            "MAINTREESPECIES": 3,
            "MEASUREMENTDATE": "2026-10-02T00:00:00+03:00",
        },
    }
    route = respx_mock.get(url__startswith=HABITAT_WFS_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "numberMatched": 1, "features": [feature]}
        )
    )
    result = await handle_query_key_habitats_fi(
        {"bbox": {"min_x": 29.7, "min_y": 62.58, "max_x": 29.8, "max_y": 62.62}},
        client=client,
    )
    assert route.calls.last.request.url.params["typeNames"] == "v1:habitat"
    assert isinstance(result, QueryKeyHabitatsOutput)
    assert result.truncated is False
    habitat = result.habitats[0]
    assert habitat.habitat_id == "habitat.42"
    assert habitat.habitat_type_code == "614"
    assert habitat.habitat_subtype_code == "43"
    assert habitat.cutting_restriction_code == "9"
    assert habitat.area_ha == 0.303
    assert habitat.measurement_date == "2026-10-02"
    assert habitat.centroid is not None
