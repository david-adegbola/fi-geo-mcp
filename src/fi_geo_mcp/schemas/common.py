"""Shared spatial Pydantic schemas (coordinates, bounding boxes, CRS enums)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SupportedCRS = Literal["EPSG:4326", "EPSG:3067"]


class WGS84Point(BaseModel):
    lon: float = Field(..., description="Longitude in decimal degrees (WGS84, EPSG:4326).")
    lat: float = Field(..., description="Latitude in decimal degrees (WGS84, EPSG:4326).")


class TM35FINPoint(BaseModel):
    easting: float = Field(..., description="Easting (E) in meters (ETRS-TM35FIN, EPSG:3067).")
    northing: float = Field(..., description="Northing (N) in meters (ETRS-TM35FIN, EPSG:3067).")


class DualCoordinate(BaseModel):
    wgs84: WGS84Point
    etrs_tm35fin: TM35FINPoint


class NoInput(BaseModel):
    """Input model for tools that take no arguments."""


class BBoxInput(BaseModel):
    min_x: float = Field(..., description="Minimum X (lon for EPSG:4326, easting for EPSG:3067).")
    min_y: float = Field(..., description="Minimum Y (lat for EPSG:4326, northing for EPSG:3067).")
    max_x: float = Field(..., description="Maximum X (lon for EPSG:4326, easting for EPSG:3067).")
    max_y: float = Field(..., description="Maximum Y (lat for EPSG:4326, northing for EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the bounding box.")

    @model_validator(mode="after")
    def validate_bbox_values(self) -> BBoxInput:
        vals = (self.min_x, self.min_y, self.max_x, self.max_y)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Bounding box coordinates must be finite numbers.")
        if self.min_x >= self.max_x:
            raise ValueError("min_x must be strictly less than max_x.")
        if self.min_y >= self.max_y:
            raise ValueError("min_y must be strictly less than max_y.")
        return self
