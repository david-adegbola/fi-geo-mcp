"""Schemas for geocode_place_fi and reverse_geocode_fi MCP tools."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from fi_geo_mcp.schemas.common import (
    BBoxInput,
    DualCoordinate,
    NetworkOutput,
    SupportedCRS,
    WGS84Point,
)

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
    region: str | None = Field(
        default=None,
        max_length=100,
        description=(
            "Optional region or administrative context appended to the search query "
            "(e.g. 'Pohjois-Karjala'). This helps rank matches but is not a strict filter."
        ),
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description=(
            "Optional strict search bounds within Finland (EPSG:4326 or EPSG:3067). "
            "Use this to exclude same-name places outside a region."
        ),
    )
    near: WGS84Point | None = Field(
        default=None,
        description=(
            "Optional approximate WGS84 location to prioritize nearby matches. "
            "This ranks results but does not exclude farther matches."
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

    @field_validator("region")
    @classmethod
    def strip_region(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class GeocodeMatch(BaseModel):
    label: str = Field(..., description="Human-readable formatted label from NLS.")
    name: str = Field(..., description="Primary place or street name.")
    municipality: str | None = Field(
        default=None, description="Municipality identifier or name as provided by NLS."
    )
    region: str | None = Field(
        default=None, description="Region identifier or name as provided by NLS."
    )
    source: str = Field(
        ..., description="NLS source dataset (e.g. 'addresses', 'geographic-names')."
    )
    layer: str | None = Field(default=None, description="Pelias layer/feature type.")
    confidence: float | None = Field(
        default=None, description="Match confidence score (0.0-1.0) if provided."
    )
    coordinates: DualCoordinate


class GeocodePlaceOutput(NetworkOutput):
    query: str
    count: int
    results: list[GeocodeMatch]
    ambiguous: bool = Field(
        ...,
        description=(
            "True when multiple exact-name results resolve to different locations. "
            "Narrow the search with bbox or near before selecting a result."
        ),
    )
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


class ReverseGeocodeOutput(NetworkOutput):
    query_coordinates: DualCoordinate
    count: int
    results: list[ReverseGeocodeMatch]
    attribution: str = Field(default=NLS_ATTRIBUTION)
