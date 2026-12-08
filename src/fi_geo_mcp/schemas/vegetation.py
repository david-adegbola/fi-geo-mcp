"""Schemas for get_vegetation_index_fi (Copernicus Sentinel-2 NDVI statistics)."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import NetworkOutput, SupportedCRS
from fi_geo_mcp.schemas.geoprocessing import GeoJSONGeometry

COPERNICUS_ATTRIBUTION = (
    "Contains modified Copernicus Sentinel data, processed by the Copernicus Data Space Ecosystem."
)
MAX_NDVI_AREA_KM2 = 25.0
MAX_NDVI_DAYS = 366


class GetVegetationIndexInput(BaseModel):
    area: GeoJSONGeometry = Field(
        ...,
        description=(
            f"Polygon or MultiPolygon in Finland, at most {MAX_NDVI_AREA_KM2:g} km2 and 1000 "
            "vertices (e.g. a forest stand from query_forest_stands_fi)."
        ),
    )
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of `area`.")
    start_date: dt.date = Field(..., description="First day (YYYY-MM-DD).")
    end_date: dt.date = Field(
        ..., description=f"Last day (YYYY-MM-DD), at most {MAX_NDVI_DAYS} days after start_date."
    )
    interval_days: int = Field(
        default=10, ge=5, le=31, description="Aggregation interval in days (5-31, default 10)."
    )
    max_cloud_coverage: int = Field(
        default=40,
        ge=0,
        le=100,
        description="Skip Sentinel-2 scenes with more scene cloud cover than this percent.",
    )


class NdviInterval(BaseModel):
    start: str
    end: str
    mean: float | None = None
    min: float | None = None
    max: float | None = None
    std_dev: float | None = None
    valid_fraction: float = Field(
        ..., description="Share of pixels with a cloud-free observation (0-1)."
    )


class GetVegetationIndexOutput(NetworkOutput):
    area_km2: float
    start_date: str
    end_date: str
    intervals: list[NdviInterval] = Field(
        default_factory=list, description="Intervals with at least one cloud-free pixel."
    )
    skipped_intervals: int = Field(
        default=0, description="Intervals with no cloud-free observation (omitted)."
    )
    notes: list[str] = Field(default_factory=list)
    attribution: str = Field(default=COPERNICUS_ATTRIBUTION)
