"""Schemas for get_ground_conditions_fi (Finnish Meteorological Institute open data)."""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import DualCoordinate, NetworkOutput, SupportedCRS

FMI_ATTRIBUTION = (
    "Contains open data from the Finnish Meteorological Institute (Ilmatieteen laitos), CC BY 4.0."
)


class GetGroundConditionsInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the input coordinates.")
    days: int = Field(
        default=7,
        ge=1,
        le=14,
        description="Days of daily observations to return, most recent last (1-14, default 7).",
    )
    include_forecast: bool = Field(
        default=True,
        description="If True (default), add a 48-hour point forecast at 6-hour steps.",
    )

    @model_validator(mode="after")
    def validate_finite(self) -> GetGroundConditionsInput:
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class DailyObservation(BaseModel):
    date: str = Field(..., description="Observation date (YYYY-MM-DD, UTC).")
    snow_depth_cm: float | None = Field(
        default=None, description="Snow depth in cm (0 when the station reports no snow)."
    )
    mean_temp_c: float | None = Field(default=None, description="Daily mean air temperature.")
    min_temp_c: float | None = Field(default=None, description="Daily minimum air temperature.")
    max_temp_c: float | None = Field(default=None, description="Daily maximum air temperature.")
    precipitation_mm: float | None = Field(default=None, description="Daily precipitation (mm).")


class ForecastStep(BaseModel):
    time: str = Field(..., description="Forecast time (ISO 8601, UTC).")
    temperature_c: float | None = Field(default=None, description="Air temperature (degC).")
    precipitation_mm_per_h: float | None = Field(
        default=None, description="Precipitation intensity (mm/h)."
    )
    wind_speed_ms: float | None = Field(default=None, description="Wind speed (m/s).")


class ObservationStation(BaseModel):
    location: DualCoordinate = Field(..., description="Station location.")
    distance_km: float = Field(..., description="Distance from the query point in km.")


class GetGroundConditionsOutput(NetworkOutput):
    query_coordinates: DualCoordinate
    station: ObservationStation | None = Field(
        default=None, description="Nearest FMI station with daily observations, if any."
    )
    latest_snow_depth_cm: float | None = Field(
        default=None, description="Most recent reported snow depth at the station (cm)."
    )
    daily_observations: list[DailyObservation]
    forecast: list[ForecastStep]
    notes: list[str] = Field(
        default_factory=list,
        description="Caveats, e.g. no nearby station. Soil frost observations are not "
        "available through FMI open data, so ground bearing must be inferred from snow and "
        "temperature.",
    )
    attribution: str = Field(default=FMI_ATTRIBUTION)
