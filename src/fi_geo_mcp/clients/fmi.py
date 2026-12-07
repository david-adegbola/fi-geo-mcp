"""Finnish Meteorological Institute (FMI) open data WFS client (stored queries, no API key)."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET  # noqa: S405 - bounded body; no DTD/external entities used
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamParseError

FMI_WFS_PATH = "/wfs"
FMI_DAILY_QUERY = "fmi::observations::weather::daily::simple"
FMI_FORECAST_QUERY = "fmi::forecast::harmonie::surface::point::simple"
FMI_DAILY_PARAMETERS = "snow,tday,tmin,tmax,rrday"
FMI_FORECAST_PARAMETERS = "temperature,precipitation1h,windspeedms"
# Search windows around the point (degrees lat, degrees lon), widened once if empty.
FMI_STATION_WINDOWS = ((0.3, 0.6), (1.0, 2.0))

_NS = {
    "wfs": "http://www.opengis.net/wfs/2.0",
    "gml": "http://www.opengis.net/gml/3.2",
    "BsWfs": "http://xml.fmi.fi/schema/wfs/2.0",
}

# (lat, lon), time, parameter, value
Observation = tuple[tuple[float, float], str, str, float | None]


class FmiClient(BaseSpatialClient):
    """Async client for FMI open data WFS 2.0.0 BsWfs simple-feature stored queries."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.fmi_base_url)

    async def daily_observations(
        self, *, lat: float, lon: float, days: int, now: datetime | None = None
    ) -> list[Observation]:
        """Daily observations from stations near the point, widening the window once."""
        end = (now or datetime.now(UTC)).replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=days)
        for dlat, dlon in FMI_STATION_WINDOWS:
            observations = await self._stored_query(
                FMI_DAILY_QUERY,
                {
                    "bbox": f"{lon - dlon:.4f},{lat - dlat:.4f},{lon + dlon:.4f},{lat + dlat:.4f}",
                    "parameters": FMI_DAILY_PARAMETERS,
                    "starttime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "endtime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
                operation="fmi_daily_observations",
            )
            if observations:
                return observations
        return []

    async def forecast(
        self, *, lat: float, lon: float, hours: int = 48, now: datetime | None = None
    ) -> list[Observation]:
        end = (now or datetime.now(UTC)) + timedelta(hours=hours)
        return await self._stored_query(
            FMI_FORECAST_QUERY,
            {
                "latlon": f"{lat:.5f},{lon:.5f}",
                "parameters": FMI_FORECAST_PARAMETERS,
                "timestep": "360",
                "endtime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            operation="fmi_forecast",
        )

    async def _stored_query(
        self, query_id: str, extra: dict[str, Any], *, operation: str
    ) -> list[Observation]:
        params: dict[str, Any] = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "getFeature",
            "storedquery_id": query_id,
            **extra,
        }
        body, _ = await self._get_bytes(FMI_WFS_PATH, params=params, operation=operation)
        return parse_bswfs(body, operation=operation)


def parse_bswfs(body: bytes, *, operation: str) -> list[Observation]:
    """Parse an FMI BsWfs simple-feature collection into observation tuples."""
    if b"<!DOCTYPE" in body[:2048] or b"<!ENTITY" in body:
        raise UpstreamParseError(
            f"FMI returned XML with a DTD during {operation}.", details={"operation": operation}
        )
    try:
        root = ET.fromstring(body)  # noqa: S314 - DTDs rejected above; size capped upstream
    except ET.ParseError as exc:
        raise UpstreamParseError(
            f"FMI returned invalid XML during {operation}.", details={"operation": operation}
        ) from exc
    if root.tag.endswith("ExceptionReport"):
        raise UpstreamParseError(
            f"FMI returned an exception report during {operation}.",
            details={"operation": operation},
        )
    observations: list[Observation] = []
    for element in root.iter(f"{{{_NS['BsWfs']}}}BsWfsElement"):
        pos = element.findtext("BsWfs:Location/gml:Point/gml:pos", namespaces=_NS)
        time = element.findtext("BsWfs:Time", namespaces=_NS)
        name = element.findtext("BsWfs:ParameterName", namespaces=_NS)
        raw = element.findtext("BsWfs:ParameterValue", namespaces=_NS)
        if not pos or not time or not name:
            continue
        try:
            lat_s, lon_s = pos.split()[:2]
            location = (float(lat_s), float(lon_s))
        except ValueError:
            continue
        try:
            value: float | None = float(raw) if raw is not None else None
        except ValueError:
            value = None
        if value is not None and not math.isfinite(value):
            value = None
        observations.append((location, time.strip(), name.strip(), value))
    return observations


def group_by_location(
    observations: list[Observation],
) -> dict[tuple[float, float], dict[str, dict[str, float | None]]]:
    """Map station (lat, lon) -> time -> parameter -> value."""
    grouped: dict[tuple[float, float], dict[str, dict[str, float | None]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for location, time, name, value in observations:
        grouped[location][time][name] = value
    return grouped
