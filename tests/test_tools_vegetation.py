"""Mocked tests for get_vegetation_index_fi (Copernicus Statistical API). Never live."""

from __future__ import annotations

import datetime as dt
import json

import httpx
import respx

from fi_geo_mcp.clients.copernicus import CopernicusClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.vegetation import GetVegetationIndexOutput
from fi_geo_mcp.tools.vegetation import handle_get_vegetation_index_fi

CFG = Settings()
TODAY = dt.date(2026, 12, 8)
SECRET = "s3cr3t-value-do-not-leak"


def _square(x0: float, y0: float, size: float) -> dict:
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"type": "Polygon", "coordinates": [ring]}


STAND = _square(430000, 6900000, 200)
PAYLOAD = {
    "area": STAND,
    "crs": "EPSG:3067",
    "start_date": "2026-06-01",
    "end_date": "2026-06-30",
    "interval_days": 10,
}


def _stats(mean: float, samples: int, no_data: int) -> dict:
    return {
        "outputs": {
            "ndvi": {
                "bands": {
                    "B0": {
                        "stats": {
                            "min": 0.31,
                            "max": 0.9,
                            "mean": mean,
                            "stDev": 0.05,
                            "sampleCount": samples,
                            "noDataCount": no_data,
                        }
                    }
                }
            }
        }
    }


STATS_RESPONSE = {
    "status": "OK",
    "data": [
        {
            "interval": {"from": "2026-06-01T00:00:00Z", "to": "2026-06-11T00:00:00Z"},
            **_stats(0.781234, 400, 40),
        },
        {
            "interval": {"from": "2026-06-11T00:00:00Z", "to": "2026-06-21T00:00:00Z"},
            **_stats("NaN", 400, 400),
        },
    ],
}


async def _call(http_client: httpx.AsyncClient, payload: dict, **creds: object):
    client = CopernicusClient(settings=CFG, http_client=http_client)
    kwargs = {"client_id": "my-client", "client_secret": SECRET, **creds}
    return await handle_get_vegetation_index_fi(payload, client=client, today=TODAY, **kwargs)


async def test_ndvi_uses_caller_credentials_and_parses_intervals(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    token = respx_mock.post(CFG.copernicus_token_url).mock(
        return_value=httpx.Response(200, json={"access_token": "tok-123", "expires_in": 600})
    )
    stats = respx_mock.post(CFG.copernicus_statistics_url).mock(
        return_value=httpx.Response(200, json=STATS_RESPONSE)
    )
    result = await _call(http_client, PAYLOAD)

    assert isinstance(result, GetVegetationIndexOutput)
    form = token.calls.last.request.content.decode()
    assert "grant_type=client_credentials" in form and "client_id=my-client" in form
    request = stats.calls.last.request
    assert request.headers["Authorization"] == "Bearer tok-123"
    body = json.loads(request.content)
    assert body["input"]["bounds"]["properties"]["crs"].endswith("/3067")
    assert body["input"]["data"][0]["dataFilter"]["maxCloudCoverage"] == 40
    assert body["aggregation"]["aggregationInterval"] == {"of": "P10D"}
    assert body["aggregation"]["timeRange"]["to"] == "2026-07-01T00:00:00Z"
    assert "SCL" in body["aggregation"]["evalscript"]
    assert result.area_km2 == 0.04
    assert len(result.intervals) == 1 and result.skipped_intervals == 1
    first = result.intervals[0]
    assert first.start == "2026-06-01" and first.mean == 0.7812
    assert first.valid_fraction == 0.9
    assert "Copernicus" in result.attribution


async def test_ndvi_requires_credentials_without_calling_upstream(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(url__startswith="https://")
    result = await _call(http_client, PAYLOAD, client_secret=None)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "MISSING_API_KEY"
    assert route.call_count == 0


async def test_ndvi_rejected_credentials_map_to_auth_error_without_leaking(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(CFG.copernicus_token_url).mock(
        return_value=httpx.Response(401, json={"error": "invalid_client"})
    )
    result = await _call(http_client, PAYLOAD)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "UPSTREAM_AUTH_ERROR"
    assert "X-Copernicus-Client-Id" in result.message
    assert SECRET not in result.model_dump_json()


async def test_ndvi_caps_area_and_time_range(http_client: httpx.AsyncClient) -> None:
    big = {**PAYLOAD, "area": _square(430000, 6900000, 6000)}  # 36 km2
    result = await _call(http_client, big)
    assert isinstance(result, ToolErrorResponse) and "limit is 25" in result.message
    long_range = {**PAYLOAD, "start_date": "2025-01-01", "end_date": "2026-06-30"}
    result = await _call(http_client, long_range)
    assert isinstance(result, ToolErrorResponse) and "366 days" in result.message
    point = {**PAYLOAD, "area": {"type": "Point", "coordinates": [430000, 6900000]}}
    result = await _call(http_client, point)
    assert isinstance(result, ToolErrorResponse) and "Polygon" in result.message


def test_http_requests_never_fall_back_to_server_copernicus_credentials() -> None:
    from types import SimpleNamespace

    from pydantic import SecretStr

    from fi_geo_mcp.server import _resolve_copernicus_credentials

    settings = Settings(
        copernicus_client_id="server-id", copernicus_client_secret=SecretStr("server-secret")
    )
    app_ctx = SimpleNamespace(settings=settings)

    def ctx(request: object) -> SimpleNamespace:
        return SimpleNamespace(request_context=SimpleNamespace(request=request))

    no_headers = SimpleNamespace(headers={})
    assert _resolve_copernicus_credentials(ctx(no_headers), app_ctx) == (None, None)
    caller = SimpleNamespace(
        headers={"x-copernicus-client-id": " me ", "x-copernicus-client-secret": "mine"}
    )
    assert _resolve_copernicus_credentials(ctx(caller), app_ctx) == ("me", "mine")
    assert _resolve_copernicus_credentials(ctx(None), app_ctx) == ("server-id", "server-secret")
