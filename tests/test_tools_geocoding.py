"""Mocked tool tests for geocode_place_fi and reverse_geocode_fi."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.nls import GEOCODING_REVERSE_PATH, GEOCODING_SEARCH_PATH, NLSClient
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.geocoding import GeocodePlaceOutput, ReverseGeocodeOutput
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi, handle_reverse_geocode_fi
from tests.conftest import TEST_API_KEY, TEST_BASE_URL

SEARCH_URL = f"{TEST_BASE_URL}{GEOCODING_SEARCH_PATH}"
REVERSE_URL = f"{TEST_BASE_URL}{GEOCODING_REVERSE_PATH}"

JOENSUU_FEATURE = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [29.7636, 62.601]},
    "properties": {
        "label": "Joensuu, Pohjois-Karjala",
        "name": "Joensuu",
        "localadmin": "Joensuu",
        "region": "Pohjois-Karjala",
        "source": "geographic-names",
        "layer": "locality",
        "confidence": 0.98,
    },
}

HELSINKI_REVERSE_FEATURE = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [24.952548, 60.16952]},
    "properties": {
        "label": "Senaatintori, Helsinki",
        "name": "Senaatintori",
        "localadmin": "Helsinki",
        "region": "Uusimaa",
        "source": "addresses",
        "layer": "address",
        "confidence": 0.95,
        "distance": 0.042,
    },
}


async def test_geocode_place_happy_path(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [JOENSUU_FEATURE]}
        )
    )

    result = await handle_geocode_place_fi(
        {"query": "Joensuu", "sources": ["geographic-names"], "lang": "sv", "limit": 3},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert route.called
    params = route.calls.last.request.url.params
    assert params["text"] == "Joensuu"
    assert params["sources"] == "geographic-names"
    assert params["lang"] == "sv"
    assert params["size"] == "5"

    assert isinstance(result, GeocodePlaceOutput)
    assert result.count == 1
    assert result.ambiguous is False
    match = result.results[0]
    assert match.name == "Joensuu"
    assert match.municipality == "Joensuu"
    assert match.source == "geographic-names"
    assert match.confidence == 0.98
    assert abs(match.coordinates.wgs84.lon - 29.7636) < 1e-6
    assert match.coordinates.etrs_tm35fin.easting > 600_000
    assert "CC BY 4.0" in result.attribution


async def test_geocode_place_flags_same_name_results_when_limit_is_one(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    namesake = {
        **JOENSUU_FEATURE,
        "geometry": {"type": "Point", "coordinates": [24.8541268, 61.8477695]},
        "properties": {
            **JOENSUU_FEATURE["properties"],
            "localadmin": "182",
            "region": "13",
        },
    }
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200,
            json={"type": "FeatureCollection", "features": [namesake, JOENSUU_FEATURE]},
        )
    )

    result = await handle_geocode_place_fi(
        {"query": "Joensuu", "limit": 1},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert isinstance(result, GeocodePlaceOutput)
    assert result.count == 1
    assert result.ambiguous is True


async def test_geocode_place_context_is_forwarded_to_nls(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [JOENSUU_FEATURE]}
        )
    )

    result = await handle_geocode_place_fi(
        {
            "query": "Joensuu",
            "region": "Pohjois-Karjala",
            "bbox": {
                "min_x": 29.4,
                "min_y": 62.4,
                "max_x": 30.1,
                "max_y": 62.8,
                "crs": "EPSG:4326",
            },
            "near": {"lon": 29.7636, "lat": 62.601},
        },
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert isinstance(result, GeocodePlaceOutput)
    assert result.ambiguous is False
    params = route.calls.last.request.url.params
    assert params["text"] == "Joensuu, Pohjois-Karjala"
    assert params["size"] == "25"
    assert params["boundary.rect.min_lon"] == "29.4"
    assert params["boundary.rect.min_lat"] == "62.4"
    assert params["boundary.rect.max_lon"] == "30.1"
    assert params["boundary.rect.max_lat"] == "62.8"
    assert params["focus.point.lon"] == "29.7636"
    assert params["focus.point.lat"] == "62.601"


async def test_geocode_place_tm35fin_bbox_is_transformed_to_wgs84(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )

    await handle_geocode_place_fi(
        {
            "query": "Joensuu",
            "bbox": {
                "min_x": 640_000,
                "min_y": 6_943_000,
                "max_x": 644_000,
                "max_y": 6_947_000,
                "crs": "EPSG:3067",
            },
        },
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    params = route.calls.last.request.url.params
    min_lon = float(params["boundary.rect.min_lon"])
    min_lat = float(params["boundary.rect.min_lat"])
    max_lon = float(params["boundary.rect.max_lon"])
    max_lat = float(params["boundary.rect.max_lat"])
    assert 29.0 < min_lon < max_lon < 30.0
    assert 62.0 < min_lat < max_lat < 63.0


async def test_geocode_place_rejects_out_of_finland_context_without_http(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )

    result = await handle_geocode_place_fi(
        {"query": "Joensuu", "near": {"lon": 18.0, "lat": 60.0}},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert isinstance(result, ToolErrorResponse)
    assert result.error == "OUT_OF_FINLAND_BOUNDS"
    assert not route.called


async def test_geocode_place_empty_results(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )

    result = await handle_geocode_place_fi(
        {"query": "NonexistentPlaceXYZ"},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )
    assert isinstance(result, GeocodePlaceOutput)
    assert result.count == 0
    assert result.results == []


async def test_geocode_place_malformed_input(nls_client: NLSClient) -> None:
    res_empty = await handle_geocode_place_fi({"query": " "}, client=nls_client)
    assert isinstance(res_empty, ToolErrorResponse)
    assert res_empty.error == "INVALID_INPUT"

    res_cap = await handle_geocode_place_fi({"query": "Joensuu", "limit": 100}, client=nls_client)
    assert isinstance(res_cap, ToolErrorResponse)
    assert res_cap.error == "INVALID_INPUT"


async def test_geocode_place_upstream_429(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "12"}, text="Rate limited")
    )
    result = await handle_geocode_place_fi(
        {"query": "Helsinki"}, client=nls_client, secret_value=TEST_API_KEY
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "UPSTREAM_RATE_LIMITED"
    assert result.details == {"upstream_status": 429, "retry_after_seconds": 12}


async def test_reverse_geocode_wgs84_happy_path(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=REVERSE_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [HELSINKI_REVERSE_FEATURE]}
        )
    )

    result = await handle_reverse_geocode_fi(
        {"x": 24.952548, "y": 60.16952, "crs": "EPSG:4326"},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert route.called
    assert isinstance(result, ReverseGeocodeOutput)
    assert result.count == 1
    assert result.results[0].name == "Senaatintori"
    assert result.results[0].distance_m == 42.0
    assert "CC BY 4.0" in result.attribution


async def test_reverse_geocode_tm35fin_converts_locally(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=REVERSE_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [JOENSUU_FEATURE]}
        )
    )

    result = await handle_reverse_geocode_fi(
        {"x": 641858.777, "y": 6944173.334, "crs": "EPSG:3067", "limit": 2},
        client=nls_client,
        secret_value=TEST_API_KEY,
    )

    assert route.called
    params = route.calls.last.request.url.params
    assert abs(float(params["point.lon"]) - 29.76) < 0.05
    assert abs(float(params["point.lat"]) - 62.60) < 0.05
    assert isinstance(result, ReverseGeocodeOutput)
    assert result.count == 1


async def test_reverse_geocode_out_of_finland_rejected_without_http(
    nls_client: NLSClient,
) -> None:
    result = await handle_reverse_geocode_fi(
        {"x": 2.3522, "y": 48.8566, "crs": "EPSG:4326"},
        client=nls_client,
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "OUT_OF_FINLAND_BOUNDS"


async def test_geocode_place_parses_nls_list_of_name_dicts(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    nls_real_shape = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [29.7636, 62.601]},
        "properties": {
            "label": "Joensuu",
            "name": [
                {"placeNameId": 40008539, "spelling": "Joensuu", "language": "fin"},
            ],
            "source": "geographic-names",
        },
    }
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [nls_real_shape]}
        )
    )
    result = await handle_geocode_place_fi(
        {"query": "Joensuu"}, client=nls_client, secret_value=TEST_API_KEY
    )
    assert isinstance(result, GeocodePlaceOutput)
    assert result.results[0].name == "Joensuu"
    assert result.results[0].label == "Joensuu"
