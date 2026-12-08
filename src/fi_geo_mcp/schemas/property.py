"""Schemas for lookup_property_fi (NLS cadastral register, open parcels)."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import DualCoordinate, NetworkOutput, SupportedCRS

NLS_CADASTRAL_ATTRIBUTION = (
    "Contains data from the National Land Survey of Finland (Maanmittauslaitos) "
    "Cadastral Register, CC BY 4.0."
)
MAX_PARCELS = 50


class LookupPropertyInput(BaseModel):
    property_id: str | None = Field(
        default=None,
        description=(
            "Property ID (kiinteistötunnus), either in the hyphenated form '49-452-2-1321' "
            "(municipality-village-group-unit) or as 14 digits '04945200021321'. Give this "
            "or a point (x, y), not both."
        ),
    )
    x: float | None = Field(
        default=None, description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067)."
    )
    y: float | None = Field(
        default=None, description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067)."
    )
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of x and y.")
    include_geometry: bool = Field(
        default=False,
        description="Include each parcel's boundary as a GeoJSON Polygon in WGS84.",
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=MAX_PARCELS,
        description=f"Maximum number of parcels to return (1-{MAX_PARCELS}, default 20).",
    )

    @model_validator(mode="after")
    def validate_one_target(self) -> LookupPropertyInput:
        has_point = self.x is not None or self.y is not None
        if (self.property_id is None) == (not has_point):
            raise ValueError("Give either property_id or a point (x and y), not both.")
        if has_point:
            if self.x is None or self.y is None:
                raise ValueError("A point needs both x and y.")
            if not (math.isfinite(self.x) and math.isfinite(self.y)):
                raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class Parcel(BaseModel):
    area_ha: float = Field(..., description="Parcel area in hectares (planar, EPSG:3067).")
    centroid: DualCoordinate
    contains_query_point: bool | None = Field(
        default=None, description="True for the parcel containing the queried point."
    )
    geometry: dict[str, Any] | None = Field(
        default=None, description="Parcel boundary (GeoJSON, WGS84), if include_geometry."
    )


class LookupPropertyOutput(NetworkOutput):
    found: bool
    property_id: str | None = Field(default=None, description="14-digit property ID.")
    property_id_display: str | None = Field(
        default=None, description="Hyphenated property ID, e.g. 49-452-2-1321."
    )
    municipality_code: str | None = Field(
        default=None, description="Three-digit municipality code from the property ID."
    )
    query_coordinates: DualCoordinate | None = None
    parcel_count: int = Field(default=0, description="Number of parcels (palstat) returned.")
    total_area_ha: float = Field(default=0.0, description="Sum of returned parcel areas.")
    truncated: bool = False
    parcels: list[Parcel] = Field(default_factory=list)
    register_date: str | None = Field(
        default=None, description="Date of the cadastral register snapshot (YYYY-MM-DD)."
    )
    notes: list[str] = Field(default_factory=list)
    attribution: str = Field(default=NLS_CADASTRAL_ATTRIBUTION)
