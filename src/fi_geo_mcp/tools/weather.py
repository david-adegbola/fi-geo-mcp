"""Handler for get_ground_conditions_fi MCP tool (FMI open data)."""

from __future__ import annotations

import math
from datetime import datetime

from fi_geo_mcp.clients.fmi import FmiClient, group_by_location
from fi_geo_mcp.crs import assert_within_finland_point, to_dual_coordinate, transform_point
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.weather import (
    DailyObservation,
    ForecastStep,
    GetGroundConditionsInput,
    GetGroundConditionsOutput,
    ObservationStation,
)
from fi_geo_mcp.tools._common import parse_input


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _zero_if_none_reported(value: float | None) -> float | None:
    # FMI reports -1 for "no snow cover" (snow) and "no precipitation" (rrday).
    return 0.0 if value is not None and value < 0 else value


async def handle_get_ground_conditions_fi(
    payload: GetGroundConditionsInput | dict,
    *,
    client: FmiClient,
    now: datetime | None = None,
) -> GetGroundConditionsOutput | ToolErrorResponse:
    """Nearest-station snow/temperature/precipitation history plus a point forecast."""
    req = parse_input(GetGroundConditionsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        assert_within_finland_point(req.x, req.y, req.crs)
        lon, lat = (
            (req.x, req.y)
            if req.crs == "EPSG:4326"
            else transform_point(req.x, req.y, "EPSG:3067", "EPSG:4326")
        )
        notes: list[str] = []
        stations = group_by_location(
            await client.daily_observations(lat=lat, lon=lon, days=req.days, now=now)
        )
        station: ObservationStation | None = None
        daily: list[DailyObservation] = []
        if stations:
            (s_lat, s_lon), by_time = min(
                stations.items(),
                key=lambda item: _haversine_km(lat, lon, item[0][0], item[0][1]),
            )
            station = ObservationStation(
                location=to_dual_coordinate(s_lon, s_lat, "EPSG:4326"),
                distance_km=round(_haversine_km(lat, lon, s_lat, s_lon), 1),
            )
            for time in sorted(by_time):
                values = by_time[time]
                daily.append(
                    DailyObservation(
                        date=time[:10],
                        snow_depth_cm=_zero_if_none_reported(values.get("snow")),
                        mean_temp_c=values.get("tday"),
                        min_temp_c=values.get("tmin"),
                        max_temp_c=values.get("tmax"),
                        precipitation_mm=_zero_if_none_reported(values.get("rrday")),
                    )
                )
        else:
            notes.append("No FMI weather station with daily observations within ~110 km.")

        forecast: list[ForecastStep] = []
        if req.include_forecast:
            grouped = group_by_location(await client.forecast(lat=lat, lon=lon, now=now))
            for by_time in grouped.values():
                for time in sorted(by_time):
                    values = by_time[time]
                    forecast.append(
                        ForecastStep(
                            time=time,
                            temperature_c=values.get("temperature"),
                            precipitation_mm_per_h=values.get("precipitation1h"),
                            wind_speed_ms=values.get("windspeedms"),
                        )
                    )
                break  # a point forecast has exactly one location

        latest_snow = next(
            (d.snow_depth_cm for d in reversed(daily) if d.snow_depth_cm is not None), None
        )
        notes.append(
            "Soil frost is not available in FMI open data; infer ground bearing capacity "
            "from snow depth and temperature history."
        )
        return GetGroundConditionsOutput(
            query_coordinates=to_dual_coordinate(req.x, req.y, req.crs),
            station=station,
            latest_snow_depth_cm=latest_snow,
            daily_observations=daily,
            forecast=forecast,
            notes=notes,
        )
    except FiGeoError as exc:
        return exc.to_response()
