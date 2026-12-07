"""Mocked tool tests for query_geographic_names_fi."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.nls import GEOGRAPHIC_NAMES_ITEMS_PATH, NLSClient
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.geographic_names import QueryGeographicNamesOutput
from fi_geo_mcp.tools.geographic_names import handle_query_geographic_names_fi
from tests.conftest import TEST_API_KEY, TEST_BASE_URL

PLACES_URL = f"{TEST_BASE_URL}{GEOGRAPHIC_NAMES_ITEMS_PATH}"

PIELINEN_FEATURE = {
    "type": "Feature",
    "id": "10456789",
    "geometry": {"type": "Point", "coordinates": [29.75, 63.25]},
    "properties": {
        "placeId": "10456789",
        "name": [
            {"spelling": "Pielinen", "language": "fin"},
            {"spelling": "Pielisjärvi", "language": "swe"},
        ],
        "placeType": "3020110",
        "placeTypeGroup": "3020000",
        "municipality": "Lieksa",
        "placeElevation": 93.7,
    },
}


async def test_query_geographic_names_by_name_and_truncation(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=PLACES_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "numberMatched": 42,
                "features": [PIELINEN_FEATURE],
                "links": [{"rel": "next", "href": f"{PLACES_URL}?offset=10"}],
            },
        )
    )

    result = await handle_query_geographic_names_fi(
        {"name": "Pielinen", "place_type": "3020110", "limit": 5},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert route.called
    params = route.calls.last.request.url.params
    assert params["name.spelling"] == "Pielinen"
    assert params["placeType"] == "3020110"
    assert params["limit"] == "5"
    assert params["f"] == "json"

    assert isinstance(result, QueryGeographicNamesOutput)
    assert result.count == 1
    assert result.truncated is True
    assert result.geojson is None
    feat = result.features[0]
    assert feat.place_id == "10456789"
    assert [n.spelling for n in feat.names] == ["Pielinen", "Pielisjärvi"]
    assert feat.elevation_m == 93.7
    assert feat.coordinates.etrs_tm35fin.easting > 600_000
    assert "CC BY 4.0" in result.attribution


async def test_query_geographic_names_with_tm35fin_bbox_and_geojson(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=PLACES_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "numberMatched": 1,
                "features": [PIELINEN_FEATURE],
                "links": [],
            },
        )
    )

    result = await handle_query_geographic_names_fi(
        {
            "bbox": {
                "min_x": 630000.0,
                "min_y": 7000000.0,
                "max_x": 650000.0,
                "max_y": 7030000.0,
                "crs": "EPSG:3067",
            },
            "include_geojson": True,
        },
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert route.called
    bbox_param = route.calls.last.request.url.params["bbox"]
    parts = [float(p) for p in bbox_param.split(",")]
    assert len(parts) == 4
    assert 28.0 < parts[0] < parts[2] < 31.0
    assert 62.5 < parts[1] < parts[3] < 64.0

    assert isinstance(result, QueryGeographicNamesOutput)
    assert result.truncated is False
    assert result.geojson is not None
    assert result.geojson["type"] == "FeatureCollection"
    assert len(result.geojson["features"]) == 1


async def test_query_geographic_names_requires_at_least_one_filter(
    nls_client: NLSClient,
) -> None:
    result = await handle_query_geographic_names_fi({}, client=nls_client)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


async def test_query_geographic_names_rejects_out_of_finland_bbox(
    nls_client: NLSClient,
) -> None:
    result = await handle_query_geographic_names_fi(
        {
            "bbox": {
                "min_x": -1.0,
                "min_y": 51.0,
                "max_x": 0.5,
                "max_y": 52.0,
                "crs": "EPSG:4326",
            }
        },
        client=nls_client,
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "OUT_OF_FINLAND_BOUNDS"
