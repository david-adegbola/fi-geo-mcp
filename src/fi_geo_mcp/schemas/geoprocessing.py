"""Schemas for run_geo_operation_fi (offline, fixed-set geometry operations)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import SupportedCRS

MAX_INPUT_VERTICES = 5000
MAX_BUFFER_M = 5000

GeoOperation = Literal["area", "length", "distance", "buffer", "intersection"]
GeometryType = Literal[
    "Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"
]


class GeoJSONGeometry(BaseModel):
    type: GeometryType = Field(..., description="GeoJSON geometry type.")
    coordinates: list[Any] = Field(
        ..., description="GeoJSON coordinates (x/lon first) in the request's `crs`."
    )


class RunGeoOperationInput(BaseModel):
    operation: GeoOperation = Field(
        ...,
        description=(
            "area (m2/ha of polygons), length (m of lines or polygon perimeters), distance "
            "(m between geometry and geometry_b), buffer (polygon buffer_m around geometry), "
            "intersection (overlap of geometry and geometry_b, with its area)."
        ),
    )
    geometry: GeoJSONGeometry = Field(..., description="Primary GeoJSON geometry in Finland.")
    geometry_b: GeoJSONGeometry | None = Field(
        default=None, description="Second geometry; required for distance and intersection."
    )
    crs: SupportedCRS = Field(
        default="EPSG:4326",
        description="CRS of the input geometries and of any returned geometry.",
    )
    buffer_m: float | None = Field(
        default=None,
        gt=0,
        le=MAX_BUFFER_M,
        description=f"Buffer distance in metres for operation=buffer (0-{MAX_BUFFER_M}).",
    )


class RunGeoOperationOutput(BaseModel):
    operation: GeoOperation
    crs: SupportedCRS
    area_m2: float | None = Field(default=None, description="Area in m2 (EPSG:3067 planar).")
    area_ha: float | None = None
    length_m: float | None = Field(default=None, description="Length/perimeter in metres.")
    distance_m: float | None = Field(default=None, description="Minimum distance in metres.")
    intersects: bool | None = Field(default=None, description="For intersection.")
    result_geometry: dict[str, Any] | None = Field(
        default=None, description="GeoJSON result for buffer/intersection, in `crs`."
    )
    notes: list[str] = Field(default_factory=list)
