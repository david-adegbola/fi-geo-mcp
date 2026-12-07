"""Schemas for the transform_coordinates MCP tool."""

from __future__ import annotations

import math

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import BBoxInput, SupportedCRS


class TransformPointInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")

    @model_validator(mode="after")
    def validate_finite(self) -> TransformPointInput:
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class TransformCoordinatesInput(BaseModel):
    source_crs: SupportedCRS = Field(..., description="Input CRS: 'EPSG:4326' or 'EPSG:3067'.")
    target_crs: SupportedCRS = Field(..., description="Output CRS: 'EPSG:4326' or 'EPSG:3067'.")
    point: TransformPointInput | None = Field(
        default=None,
        description="Single point to transform. Mutually exclusive with 'bbox'.",
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description=(
            "Bounding box to transform (its 'crs' field is ignored in favor of 'source_crs'). "
            "Mutually exclusive with 'point'."
        ),
    )

    @model_validator(mode="after")
    def validate_exclusive_input(self) -> TransformCoordinatesInput:
        if (self.point is None) == (self.bbox is None):
            raise ValueError("Provide exactly one of 'point' or 'bbox', not both or neither.")
        return self


class TransformedBBox(BaseModel):
    min_x: float
    min_y: float
    max_x: float
    max_y: float


class TransformCoordinatesOutput(BaseModel):
    source_crs: SupportedCRS
    target_crs: SupportedCRS
    point: TransformPointInput | None = None
    bbox: TransformedBBox | None = None
    within_finland_bounds: bool = Field(
        ..., description="True if the input falls inside the Finland spatial envelope."
    )
    warnings: list[str] = Field(
        default_factory=list,
        description=(
            "Non-fatal warnings (e.g., coordinates outside Finland envelope, or identical CRS)."
        ),
    )
