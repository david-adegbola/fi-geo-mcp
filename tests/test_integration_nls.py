"""Optional live integration tests against NLS Open Data APIs.

Excluded from default `make test`. Run on demand with:
    make test-integration
Requires a valid `NLS_API_KEY` in `.env`, `.env.local`, or the environment.
"""

from __future__ import annotations

import pytest

from fi_geo_mcp.clients.base import build_async_http_client
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.geocoding import GeocodePlaceOutput, ReverseGeocodeOutput
from fi_geo_mcp.schemas.geographic_names import QueryGeographicNamesOutput
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi, handle_reverse_geocode_fi
from fi_geo_mcp.tools.geographic_names import handle_query_geographic_names_fi

pytestmark = pytest.mark.integration


def _require_live_settings() -> Settings:
    settings = Settings()
    if not settings.get_nls_api_key_value():
        pytest.skip("NLS_API_KEY is not set; skipping live NLS integration tests.")
    return settings


async def test_live_geocode_helsinki_address() -> None:
    settings = _require_live_settings()
    async with build_async_http_client(timeout_seconds=settings.nls_timeout_seconds) as http_client:
        client = NLSClient(settings=settings, http_client=http_client)
        result = await handle_geocode_place_fi(
            {
                "query": "Kirkkokatu 1 Helsinki",
                "sources": ["interpolated-road-addresses"],
                "limit": 3,
            },
            client=client,
            secret_value=settings.get_nls_api_key_value(),
        )
    assert isinstance(result, GeocodePlaceOutput)
    assert result.count >= 1
    first = result.results[0]
    assert not first.name.startswith("[")
    assert 24.8 <= first.coordinates.wgs84.lon <= 25.1
    assert 60.1 <= first.coordinates.wgs84.lat <= 60.3


async def test_live_geocode_joensuu_with_spatial_context() -> None:
    settings = _require_live_settings()
    async with build_async_http_client(timeout_seconds=settings.nls_timeout_seconds) as http_client:
        client = NLSClient(settings=settings, http_client=http_client)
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
                "limit": 5,
            },
            client=client,
            secret_value=settings.get_nls_api_key_value(),
        )
    assert isinstance(result, GeocodePlaceOutput)
    assert any(match.name == "Joensuu" and match.municipality == "167" for match in result.results)


async def test_live_reverse_geocode_helsinki_tm35fin() -> None:
    settings = _require_live_settings()
    async with build_async_http_client(timeout_seconds=settings.nls_timeout_seconds) as http_client:
        client = NLSClient(settings=settings, http_client=http_client)
        result = await handle_reverse_geocode_fi(
            {"x": 386394.843, "y": 6672051.648, "crs": "EPSG:3067", "limit": 3},
            client=client,
            secret_value=settings.get_nls_api_key_value(),
        )
    assert isinstance(result, ReverseGeocodeOutput)
    assert result.count >= 1


async def test_live_geographic_names_pielinen() -> None:
    settings = _require_live_settings()
    async with build_async_http_client(timeout_seconds=settings.nls_timeout_seconds) as http_client:
        client = NLSClient(settings=settings, http_client=http_client)
        result = await handle_query_geographic_names_fi(
            {"name": "Pielinen", "limit": 5},
            client=client,
            secret_value=settings.get_nls_api_key_value(),
        )
    assert isinstance(result, QueryGeographicNamesOutput)
    assert result.count >= 1
    assert any(
        any(n.spelling.lower() == "pielinen" for n in feat.names) for feat in result.features
    )
