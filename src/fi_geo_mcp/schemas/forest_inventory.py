"""Schemas for get_forest_inventory_fi (Luke Multi-source National Forest Inventory 2023)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from fi_geo_mcp.schemas.common import DualCoordinate, NetworkOutput, SupportedCRS

LUKE_MVMI_ATTRIBUTION = (
    "©Natural Resources Institute Finland, 2023. The Multi-source National Forest Inventory "
    "Raster Maps of 2023 (MS-NFI), CC BY 4.0."
)
MVMI_REFERENCE_YEAR = 2023
MVMI_PIXEL_SIZE_M = 16

InventoryStatus = Literal["forestry_land", "outside_forestry_land", "no_satellite_cover"]
DominantSpecies = Literal["pine", "spruce", "birch", "other_broadleaved"]


class GetForestInventoryInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of input coordinates.")
    window_pixels: Literal[1, 3, 5, 7, 9] = Field(
        default=3,
        description=(
            "Side of the square pixel window centred on the point (16 m pixels): 1 = one "
            "pixel, 3 = 48 m (default), up to 9 = 144 m. Larger windows average out the "
            "high per-pixel error."
        ),
    )

    @model_validator(mode="after")
    def validate_finite_coords(self) -> GetForestInventoryInput:
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Coordinates x and y must be finite numbers.")
        return self


class ClassEstimate(BaseModel):
    code: int = Field(..., description="Luke class code (most common in the window).")
    label: str = Field(..., description="English class label.")
    share: float = Field(..., description="Share of valid window pixels in this class (0-1).")


class StandEstimates(BaseModel):
    age_years: float | None = Field(default=None, description="Stand mean age (years).")
    mean_height_m: float | None = Field(default=None, description="Stand mean height (m).")
    mean_diameter_cm: float | None = Field(default=None, description="Stand mean diameter (cm).")
    basal_area_m2_ha: float | None = Field(default=None, description="Basal area (m2/ha).")
    canopy_cover_pct: float | None = Field(default=None, description="Canopy cover (%).")


class VolumeEstimates(BaseModel):
    total: float | None = Field(default=None, description="Growing stock volume (m3/ha).")
    pine: float | None = Field(default=None, description="Scots pine volume (m3/ha).")
    spruce: float | None = Field(default=None, description="Norway spruce volume (m3/ha).")
    birch: float | None = Field(default=None, description="Birch volume (m3/ha).")
    other_broadleaved: float | None = Field(
        default=None, description="Other broad-leaved trees volume (m3/ha)."
    )


class GetForestInventoryOutput(NetworkOutput):
    query_coordinates: DualCoordinate
    reference_year: int = Field(default=MVMI_REFERENCE_YEAR)
    pixel_size_m: int = Field(default=MVMI_PIXEL_SIZE_M)
    window_pixels: int
    window_size_m: int
    status: InventoryStatus = Field(
        ...,
        description=(
            "forestry_land when any window pixel is forestry land; outside_forestry_land for "
            "fields, built-up land, water or points outside Finland; no_satellite_cover when "
            "the forestry land has no usable satellite image."
        ),
    )
    valid_pixels: int = Field(..., description="Window pixels with forest estimates.")
    land_class: ClassEstimate | None = None
    fra_class: ClassEstimate | None = Field(
        default=None, description="Land class by the FAO Forest Resources Assessment definition."
    )
    site_main_class: ClassEstimate | None = Field(
        default=None, description="Mineral soil or peatland type."
    )
    site_fertility_class: ClassEstimate | None = None
    stand: StandEstimates = Field(default_factory=StandEstimates)
    volume_m3_ha: VolumeEstimates = Field(default_factory=VolumeEstimates)
    dominant_species: DominantSpecies | None = Field(
        default=None, description="Species group with the largest volume, if any volume."
    )
    notes: list[str] = Field(default_factory=list)
    attribution: str = Field(default=LUKE_MVMI_ATTRIBUTION)
