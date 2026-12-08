"""Schemas for query_soil_fi (Geological Survey of Finland soil map)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import DISTANCE_DESCRIPTION, AreaInput, AreaResult, DualCoordinate

GTK_ATTRIBUTION = (
    "Contains data from the Geological Survey of Finland (GTK) superficial deposits map "
    "(Maaperä), CC BY 4.0."
)

SoilScale = Literal["200k", "20k"]
SoilClass = Literal[
    "bedrock", "till", "coarse_grained", "fine_grained", "organic", "water", "unmapped", "other"
]


class QuerySoilInput(AreaInput):
    scale: SoilScale = Field(
        default="200k",
        description=(
            "Map scale: 200k (1:200 000, covers all of Finland, generalised) or 20k "
            "(1:20 000, detailed but not nationwide; may return nothing in unmapped areas)."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of soil polygons to return (1-25, default 10).",
    )


class SoilPolygon(BaseModel):
    polygon_id: str = Field(..., description="GTK feature identifier.")
    surface_soil: str = Field(..., description="Surface soil type (pintamaalaji), e.g. Savi (Sa).")
    surface_soil_class: SoilClass = Field(
        ...,
        description=(
            "Coarse class of the surface soil: organic means peat or gyttja (turve, "
            "soistuma); unmapped means GTK has not mapped it, typically built-up land."
        ),
    )
    base_soil: str | None = Field(
        default=None, description="Underlying soil type (pohjamaalaji), if recorded."
    )
    base_soil_class: SoilClass | None = Field(default=None, description="Class of base soil.")
    is_peat: bool = Field(..., description="True when the surface soil is peat or paludified.")
    landform: str | None = Field(
        default=None, description="Landform (muodostuma) from the 1:20 000 map, if any."
    )
    polygon_area_ha: float | None = Field(
        default=None,
        description="Area of the whole mapped polygon in hectares (may extend beyond the bbox).",
    )
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None,
        description=(
            "Representative centroid in both WGS84 and ETRS-TM35FIN; null for polygons over "
            "25 km2 (seas, large lakes, wide unmapped areas), where a centroid is meaningless."
        ),
    )


class QuerySoilOutput(AreaResult):
    scale: SoilScale
    count: int
    truncated: bool
    peat_present: bool = Field(..., description="True if any returned polygon is peat.")
    class_counts: dict[str, int] = Field(
        default_factory=dict, description="Number of returned polygons per surface soil class."
    )
    polygons: list[SoilPolygon]
    attribution: str = Field(default=GTK_ATTRIBUTION)
