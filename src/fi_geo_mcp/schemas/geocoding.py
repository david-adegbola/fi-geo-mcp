"""Schemas for geocode_place_fi and reverse_geocode_fi MCP tools."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from fi_geo_mcp.schemas.common import DualCoordinate, SupportedCRS

GeocodeSource = Literal[
    "geographic-names",
    "addresses",
    "interpolated-road-addresses",
    "cadastral-units",
    "mapsheets-tm35",
]
SupportedLang = Literal["fi", "sv", "en"]

NLS_ATTRIBUTION = (
    "Contains data from the National Land Survey of Finland (Maanmittauslaitos), CC BY 4.0."
)


class GeocodePlaceInput(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        max_length=200,
        description=(
            "Finnish place name, street address, or cadastral ID "
            "(e.g. 'Joensuu', 'Mannerheimintie 1, Helsinki')."
        ),
    )
    sources: list[GeocodeSource] | None = Field(
        default=None,
        description=(
            "Optional NLS data sources to restrict search. Defaults to all NLS geocoding sources."
        ),
    )
    lang: SupportedLang = Field(
        default="fi",
        description="Preferred language for place labels ('fi', 'sv', or 'en').",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=25,
        description="Maximum number of results to return (1-25, default 5).",
    )

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("query must contain at least 2 non-whitespace characters.")
        return stripped


class GeocodeMatch(BaseModel):
    label: str = Field(..., description="Human-readable formatted label from NLS.")
    name: str = Field(..., description="Primary place or street name.")
    municipality: str | None = Field(
        default=None, description="Municipality (kunta) name, if available."
    )
    region: str | None = Field(default=None, description="Region (maakunta) name, if available.")
    source: str = Field(
        ..., description="NLS source dataset (e.g. 'addresses', 'geographic-names')."
    )
    layer: str | None = Field(default=None, description="Pelias layer/feature type.")
    confidence: float | None = Field(
        default=None, description="Match confidence score (0.0-1.0) if provided."
    )
    coordinates: DualCoordinate


class GeocodePlaceOutput(BaseModel):
    query: str
    count: int
    results: list[GeocodeMatch]
    attribution: str = Field(default=NLS_ATTRIBUTION)


class ReverseGeocodeInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of input coordinates.")
    radius_km: float = Field(
        default=1.0,
        ge=0.05,
        le=20.0,
        description="Search radius in kilometers (0.05-20.0, default 1.0).",
    )
    sources: list[GeocodeSource] | None = Field(
        default=None,
        description="Optional NLS sources to search (e.g. ['addresses', 'geographic-names']).",
    )
    lang: SupportedLang = Field(
        default="fi", description="Preferred label language ('fi', 'sv', 'en')."
    )
    limit: int = Field(
        default=3, ge=1, le=10, description="Maximum number of nearest results (1-10, default 3)."
    )

    @model_validator(mode="after")
    def validate_finite_coords(self) -> ReverseGeocodeInput:
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class ReverseGeocodeMatch(GeocodeMatch):
    distance_m: float | None = Field(
        default=None,
        description="Distance from query point to matched feature in meters, if returned by NLS.",
    )


class ReverseGeocodeOutput(BaseModel):
    query_coordinates: DualCoordinate
    count: int
    results: list[ReverseGeocodeMatch]
    attribution: str = Field(default=NLS_ATTRIBUTION)
