"""Mocked tests for get_ground_conditions_fi (FMI open data WFS)."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
import respx

from fi_geo_mcp.clients.fmi import FMI_DAILY_QUERY, FmiClient, parse_bswfs
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse, UpstreamParseError
from fi_geo_mcp.schemas.weather import GetGroundConditionsOutput
from fi_geo_mcp.tools.weather import handle_get_ground_conditions_fi

WFS_URL = "https://opendata.fmi.fi/wfs"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def _element(lat: float, lon: float, time: str, name: str, value: str) -> str:
    return f"""<wfs:member><BsWfs:BsWfsElement>
      <BsWfs:Location><gml:Point><gml:pos>{lat} {lon} </gml:pos></gml:Point></BsWfs:Location>
      <BsWfs:Time>{time}</BsWfs:Time><BsWfs:ParameterName>{name}</BsWfs:ParameterName>
      <BsWfs:ParameterValue>{value}</BsWfs:ParameterValue>
    </BsWfs:BsWfsElement></wfs:member>"""


def _collection(*elements: str) -> str:
    return (
        '<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" '
        'xmlns:gml="http://www.opengis.net/gml/3.2" '
        'xmlns:BsWfs="http://xml.fmi.fi/schema/wfs/2.0">'
        + "".join(elements)
        + "</wfs:FeatureCollection>"
    )


DAILY = _collection(
    # Far station
    _element(62.23, 30.34, "2026-12-06T00:00:00Z", "snow", "12.0"),
    # Near station (Joensuu)
    _element(62.60, 29.72, "2026-12-05T00:00:00Z", "snow", "-1.0"),
    _element(62.60, 29.72, "2026-12-05T00:00:00Z", "tday", "1.0"),
    _element(62.60, 29.72, "2026-12-05T00:00:00Z", "rrday", "-1.0"),
    _element(62.60, 29.72, "2026-12-06T00:00:00Z", "snow", "4.0"),
    _element(62.60, 29.72, "2026-12-06T00:00:00Z", "tday", "-3.5"),
    _element(62.60, 29.72, "2026-12-06T00:00:00Z", "rrday", "NaN"),
)
FORECAST = _collection(
    _element(62.6, 29.76, "2026-12-08T00:00:00Z", "temperature", "1.3"),
    _element(62.6, 29.76, "2026-12-08T00:00:00Z", "windspeedms", "5.09"),
    _element(62.6, 29.76, "2026-12-08T06:00:00Z", "temperature", "0.4"),
)


def _route(respx_mock: respx.MockRouter, daily: str = DAILY) -> respx.Route:
    def responder(request: httpx.Request) -> httpx.Response:
        query = request.url.params["storedquery_id"]
        return httpx.Response(200, text=daily if query == FMI_DAILY_QUERY else FORECAST)

    return respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)


async def test_ground_conditions_picks_nearest_station_and_forecast(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = _route(respx_mock)
    client = FmiClient(settings=Settings(), http_client=http_client)
    result = await handle_get_ground_conditions_fi(
        {"x": 29.76, "y": 62.6, "days": 3}, client=client, now=NOW
    )

    first = route.calls[0].request.url.params
    assert first["storedquery_id"] == FMI_DAILY_QUERY
    assert first["starttime"] == "2026-12-04T00:00:00Z"
    assert first["endtime"] == "2026-12-07T00:00:00Z"

    assert isinstance(result, GetGroundConditionsOutput)
    assert result.station is not None
    assert result.station.distance_km < 5
    assert [d.date for d in result.daily_observations] == ["2026-12-05", "2026-12-06"]
    assert result.daily_observations[0].snow_depth_cm == 0.0
    assert result.daily_observations[0].precipitation_mm == 0.0
    assert result.daily_observations[1].mean_temp_c == -3.5
    assert result.daily_observations[1].precipitation_mm is None
    assert result.latest_snow_depth_cm == 4.0
    assert [f.time for f in result.forecast] == ["2026-12-08T00:00:00Z", "2026-12-08T06:00:00Z"]
    assert result.forecast[0].wind_speed_ms == 5.09
    assert any("Soil frost" in note for note in result.notes)
    assert "Finnish Meteorological Institute" in result.attribution


async def test_ground_conditions_widens_search_then_reports_no_station(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = _route(respx_mock, daily=_collection())
    client = FmiClient(settings=Settings(), http_client=http_client)
    result = await handle_get_ground_conditions_fi(
        {"x": 29.76, "y": 62.6, "include_forecast": False}, client=client, now=NOW
    )
    assert route.call_count == 2  # two search windows, no forecast
    assert isinstance(result, GetGroundConditionsOutput)
    assert result.station is None
    assert result.daily_observations == []
    assert result.forecast == []
    assert any("No FMI weather station" in note for note in result.notes)


async def test_ground_conditions_rejects_point_outside_finland(
    http_client: httpx.AsyncClient,
) -> None:
    client = FmiClient(settings=Settings(), http_client=http_client)
    result = await handle_get_ground_conditions_fi({"x": 2.35, "y": 48.85}, client=client)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "OUT_OF_FINLAND_BOUNDS"


def test_bswfs_parser_rejects_dtd_and_exception_reports() -> None:
    with pytest.raises(UpstreamParseError):
        parse_bswfs(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>', operation="t")
    with pytest.raises(UpstreamParseError):
        parse_bswfs(
            b"<ows:ExceptionReport xmlns:ows='http://www.opengis.net/ows/1.1'/>", operation="t"
        )
    with pytest.raises(UpstreamParseError):
        parse_bswfs(b"not xml", operation="t")
