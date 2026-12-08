"""Schemas for query_heritage_sites_fi (Finnish Heritage Agency protected sites)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import DISTANCE_DESCRIPTION, AreaInput, AreaResult, DualCoordinate

MUSEOVIRASTO_ATTRIBUTION = (
    "Contains data from the Finnish Heritage Agency (Museovirasto) cultural environment "
    "register, CC BY 4.0."
)

GeometryKind = Literal["area", "line", "point"]

HeritageCategory = Literal[
    "ancient_monument",
    "other_heritage_site",
    "built_heritage_rky",
    "protected_building",
    "world_heritage",
]


class QueryHeritageSitesInput(AreaInput):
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
        description=(
            "Maximum number of sites to return (1-25, default 10). The limit is shared "
            "fairly across categories, so one busy category does not crowd out the others."
        ),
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
    geometry_kind: GeometryKind = Field(
        ...,
        description=(
            "How the register stores the site: area, line or point. When it stores the same "
            "site in several forms, the most extensive (area, then line, then point)."
        ),
    )
    geometry_kinds: list[GeometryKind] = Field(
        default_factory=list,
        description=(
            "Every form in which the register stores this site; the site is listed once even "
            "when it has both a point and an area."
        ),
    )
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )
    buffer_zone: bool = Field(
        default=False,
        description=(
            "True for a World Heritage buffer zone (suoja-alue): the protected surroundings, "
            "not the site itself. distance_m and centroid then describe the buffer zone, "
            "which can reach kilometres from the site."
        ),
    )


class QueryHeritageSitesOutput(AreaResult):
    count: int
    truncated: bool
    sites: list[HeritageSite]
    matched_by_category: dict[str, int] = Field(
        default_factory=dict,
        description=(
            "Distinct sites found per category before the limit was applied. A category "
            "listed in truncated_categories may have more than this count."
        ),
    )
    truncated_categories: list[HeritageCategory] = Field(
        default_factory=list,
        description=(
            "Categories with more sites than returned. Query them one at a time with "
            "'categories' or a smaller area to see them all."
        ),
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Layers that failed upstream and were skipped; results may be incomplete.",
    )
    attribution: str = Field(default=MUSEOVIRASTO_ATTRIBUTION)
