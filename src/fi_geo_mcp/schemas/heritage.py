"""Schemas for query_heritage_sites_fi (Finnish Heritage Agency protected sites)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import BBoxInput, DualCoordinate

MUSEOVIRASTO_ATTRIBUTION = (
    "Contains data from the Finnish Heritage Agency (Museovirasto) cultural environment "
    "register, CC BY 4.0."
)

HeritageCategory = Literal[
    "ancient_monument",
    "other_heritage_site",
    "built_heritage_rky",
    "protected_building",
    "world_heritage",
]


class QueryHeritageSitesInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep it small (e.g. 0.5-5 km) for fast WFS queries."
        ),
    )
    categories: list[HeritageCategory] | None = Field(
        default=None,
        description=(
            "Optional categories to include: ancient_monument (kiintea muinaisjaannos, "
            "protected by the Antiquities Act), other_heritage_site, built_heritage_rky "
            "(nationally significant built cultural environments), protected_building, "
            "world_heritage. Defaults to all."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of sites to return across categories (1-25, default 10).",
    )


class HeritageSite(BaseModel):
    site_id: str = Field(..., description="Register identifier (e.g. muinaisjaannostunnus).")
    name: str = Field(..., description="Site or building name.")
    category: HeritageCategory = Field(..., description="Heritage category.")
    site_type: str | None = Field(
        default=None, description="Site type and subtype as published (e.g. asuinpaikat)."
    )
    dating: str | None = Field(default=None, description="Dating, e.g. kivikautinen.")
    municipality: str | None = Field(default=None, description="Municipality name.")
    register_url: str | None = Field(
        default=None, description="Link to the official register entry (kyppi.fi / rky.fi)."
    )
    geometry_kind: Literal["area", "point", "line"] = Field(
        ..., description="Whether the register stores the site as an area, point, or line."
    )
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryHeritageSitesOutput(BaseModel):
    count: int
    truncated: bool
    sites: list[HeritageSite]
    attribution: str = Field(default=MUSEOVIRASTO_ATTRIBUTION)
