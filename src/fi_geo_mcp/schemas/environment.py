"""Schemas for query_protected_areas_fi (SYKE Natura 2000 & Protected Sites)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import DISTANCE_DESCRIPTION, AreaInput, AreaResult, DualCoordinate

SYKE_ATTRIBUTION = (
    "Contains open environmental data from the Finnish Environment Institute (SYKE), CC BY 4.0."
)


class QueryProtectedAreasInput(AreaInput):
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of protected areas to return (1-25, default 10).",
    )


class ProtectedAreaSummary(BaseModel):
    site_id: str = Field(..., description="SYKE / INSPIRE persistent site identifier.")
    name: str = Field(..., description="Protected area or Natura 2000 site name.")
    designation: str | None = Field(
        default=None, description="Protection type or Natura 2000 designation (e.g., SAC, SPA)."
    )
    area_ha: float | None = Field(default=None, description="Area in hectares, if provided.")
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryProtectedAreasOutput(AreaResult):
    count: int
    truncated: bool
    areas: list[ProtectedAreaSummary]
    attribution: str = Field(default=SYKE_ATTRIBUTION)
