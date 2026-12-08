"""Schemas for get_site_constraints_fi (combined environmental and heritage constraints)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import BBoxInput
from fi_geo_mcp.schemas.environment import SYKE_ATTRIBUTION, ProtectedAreaSummary
from fi_geo_mcp.schemas.forestry import METSAKESKUS_ATTRIBUTION, KeyHabitat
from fi_geo_mcp.schemas.heritage import MUSEOVIRASTO_ATTRIBUTION, HeritageSite
from fi_geo_mcp.schemas.hydrology import FloodZoneExposure, GroundwaterArea, Watercourse

SITE_CONSTRAINT_ATTRIBUTIONS = [SYKE_ATTRIBUTION, METSAKESKUS_ATTRIBUTION, MUSEOVIRASTO_ATTRIBUTION]


class GetSiteConstraintsInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required site bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep it small (e.g. a stand or property, under 5 km)."
        ),
    )
    buffer_m: int = Field(
        default=0,
        ge=0,
        le=2000,
        description=(
            "Optional distance in metres to widen the bbox on every side, to catch "
            "constraints just outside the site (0-2000, default 0)."
        ),
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum items returned per layer (1-10, default 5).",
    )


class SiteConstraintFlags(BaseModel):
    """True/False per layer; null when that layer could not be checked (see warnings)."""

    protected_area: bool | None = None
    key_habitat: bool | None = None
    heritage_site: bool | None = None
    groundwater_area: bool | None = None
    flood_zone_1_100a: bool | None = None
    watercourse: bool | None = None


class GetSiteConstraintsOutput(BaseModel):
    searched_bbox_tm35fin: list[float] = Field(
        ...,
        description="Searched bbox in EPSG:3067 after the buffer: [min_e, min_n, max_e, max_n].",
    )
    buffer_m: int
    flags: SiteConstraintFlags
    protected_areas: list[ProtectedAreaSummary] = Field(default_factory=list)
    key_habitats: list[KeyHabitat] = Field(default_factory=list)
    heritage_sites: list[HeritageSite] = Field(default_factory=list)
    groundwater_areas: list[GroundwaterArea] = Field(default_factory=list)
    flood_zones_1_100a: list[FloodZoneExposure] = Field(default_factory=list)
    watercourses: list[Watercourse] = Field(default_factory=list)
    truncated: dict[str, bool] = Field(
        default_factory=dict, description="Layers with more items than returned."
    )
    warnings: list[str] = Field(
        default_factory=list, description="Per-layer failures; other layers are still valid."
    )
    attributions: list[str] = Field(default_factory=lambda: list(SITE_CONSTRAINT_ATTRIBUTIONS))
