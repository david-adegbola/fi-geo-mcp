"""Schemas for get_terrain_fi (NLS 2 m elevation model summary)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import BBoxInput, DualCoordinate, NetworkOutput, SupportedCRS

NLS_ELEVATION_ATTRIBUTION = (
    "Contains data from the National Land Survey of Finland (Maanmittauslaitos) "
    "Elevation model 2 m, CC BY 4.0."
)
MAX_TERRAIN_SIDE_M = 10_000
MAX_TERRAIN_GRID_CELLS = 200
POINT_WINDOW_M = 40

AspectDirection = Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW", "flat"]


class GetTerrainInput(BaseModel):
    x: float | None = Field(
        default=None,
        description="Point longitude (EPSG:4326) or Easting (EPSG:3067). Give a point or bbox.",
    )
    y: float | None = Field(
        default=None, description="Point latitude (EPSG:4326) or Northing (EPSG:3067)."
    )
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of x and y.")
    bbox: BBoxInput | None = Field(
        default=None,
        description=(
            f"Area to summarise instead of a point; each side at most "
            f"{MAX_TERRAIN_SIDE_M // 1000} km."
        ),
    )

    @model_validator(mode="after")
    def validate_one_target(self) -> GetTerrainInput:
        has_point = self.x is not None or self.y is not None
        if (self.bbox is None) == (not has_point):
            raise ValueError("Give either a point (x and y) or a bbox, not both.")
        if has_point:
            if self.x is None or self.y is None:
                raise ValueError("A point needs both x and y.")
            if not (math.isfinite(self.x) and math.isfinite(self.y)):
                raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class PointTerrain(BaseModel):
    coordinates: DualCoordinate
    elevation_m: float | None = Field(
        default=None, description="Ground elevation (N2000 height system, m), interpolated."
    )
    slope_deg: float | None = Field(
        default=None, description=f"Mean slope of a plane fitted over {POINT_WINDOW_M} m."
    )
    aspect_deg: float | None = Field(
        default=None,
        description="Direction the slope faces, degrees clockwise from grid north; null if flat.",
    )
    aspect_direction: AspectDirection | None = None
    local_min_m: float | None = None
    local_max_m: float | None = None
    window_size_m: int = Field(default=POINT_WINDOW_M)


class AreaTerrain(BaseModel):
    bbox_tm35fin: tuple[float, float, float, float]
    resolution_m: int = Field(..., description="Grid cell size used (2 m native or coarser).")
    cell_count: int
    valid_fraction: float = Field(..., description="Share of cells with elevation data (0-1).")
    elevation_min_m: float | None = None
    elevation_mean_m: float | None = None
    elevation_max_m: float | None = None
    relief_m: float | None = Field(default=None, description="Max minus min elevation.")
    lowest_point: DualCoordinate | None = None
    highest_point: DualCoordinate | None = None
    slope_mean_deg: float | None = None
    slope_p90_deg: float | None = Field(default=None, description="90th percentile slope.")
    slope_max_deg: float | None = None
    slope_classes: dict[str, float] = Field(
        default_factory=dict,
        description="Share of cells by slope: flat <2, gentle 2-5, moderate 5-15, "
        "steep 15-30, very_steep >=30 degrees.",
    )
    aspect_shares: dict[str, float] = Field(
        default_factory=dict,
        description="Share of non-flat (>=2 degrees) cells facing each of 8 directions.",
    )


class GetTerrainOutput(NetworkOutput):
    mode: Literal["point", "area"]
    point: PointTerrain | None = None
    area: AreaTerrain | None = None
    notes: list[str] = Field(default_factory=list)
    attribution: str = Field(default=NLS_ELEVATION_ATTRIBUTION)
