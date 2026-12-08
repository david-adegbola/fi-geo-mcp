"""Schemas for query_geographic_names_fi MCP tool."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import BBoxInput, DualCoordinate, NetworkOutput

NLS_NAMES_ATTRIBUTION = (
    "Contains data from the National Land Survey of Finland (Maanmittauslaitos) "
    "Geographic Names Register, CC BY 4.0."
)


class QueryGeographicNamesInput(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
        description="Place name spelling to filter by (e.g. 'Pielinen', 'Koli', 'Saimaa').",
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description="Optional spatial bounding box (EPSG:4326 or EPSG:3067) within Finland.",
    )
    place_type: str | None = Field(
        default=None,
        description=(
            "Optional NLS placeType code (e.g. '3020110' for lake/jarvi, '4020110' for town/city)."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of features to return (1-25, default 10).",
    )
    include_geojson: bool = Field(
        default=False,
        description=(
            "If True, also include a compact GeoJSON FeatureCollection with minimal properties."
        ),
    )

    @model_validator(mode="after")
    def validate_at_least_one_filter(self) -> QueryGeographicNamesInput:
        if self.name is not None:
            self.name = self.name.strip() or None
        if self.place_type is not None:
            self.place_type = self.place_type.strip() or None
        if self.name is None and self.bbox is None and self.place_type is None:
            raise ValueError(
                "At least one filter ('name', 'bbox', or 'place_type') must be provided "
                "to prevent unbounded queries."
            )
        return self


class PlaceNameVariant(BaseModel):
    spelling: str
    language: str | None = Field(
        default=None,
        description="ISO 639-3 / NLS language code (e.g. 'fin', 'swe', 'sme').",
    )


class GeographicNameFeature(BaseModel):
    place_id: str = Field(..., description="NLS persistent place identifier.")
    names: list[PlaceNameVariant] = Field(
        ..., description="Official spellings across languages (FI, SV, Saami)."
    )
    place_type: str | None = Field(default=None, description="NLS placeType classification.")
    place_type_group: str | None = Field(
        default=None, description="NLS placeTypeGroup classification."
    )
    municipality: str | None = Field(default=None, description="Municipality code or name.")
    elevation_m: float | None = Field(
        default=None, description="Elevation above sea level in meters, if present."
    )
    coordinates: DualCoordinate


class QueryGeographicNamesOutput(NetworkOutput):
    count: int = Field(..., description="Number of features returned in this response.")
    truncated: bool = Field(
        ..., description="True if upstream indicated additional matching features beyond 'limit'."
    )
    features: list[GeographicNameFeature]
    geojson: dict[str, Any] | None = Field(
        default=None,
        description="Compact GeoJSON FeatureCollection, populated only when include_geojson=True.",
    )
    attribution: str = Field(default=NLS_NAMES_ATTRIBUTION)
